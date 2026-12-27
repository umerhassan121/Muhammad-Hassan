"""rider_cash - part of views_vendor_api (split from the old single file; logic unchanged)."""

from decimal import ROUND_HALF_UP, Decimal
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from ...models import RiderCashHandover
from ...vendor_commission import CENT

from .core import _data, _err, vendor_api
from .dashboard import _money
from .orders import _parse_page
from .order_detail import _iso


CASH_HISTORY_PAGE_SIZE = 20

CASH_PENDING_MAX = 100

CASH_ACTIONS = ('confirm', 'reject')


def _cash_summary(vendor):
    """Ek hi query mein: pending ginti + raqam, confirm ho chuka jod, reject ginti."""
    agg = RiderCashHandover.objects.filter(receiver='vendor', vendor=vendor).aggregate(
        p_n=Count('id', filter=Q(status='pending')), p_amt=Sum('amount', filter=Q(status='pending')),
        c_n=Count('id', filter=Q(status='confirmed')), c_amt=Sum('amount', filter=Q(status='confirmed')),
        r_n=Count('id', filter=Q(status='rejected')))
    return {
        'pending_count': agg['p_n'] or 0, 'pending_amount': _money(agg['p_amt']),
        'confirmed_count': agg['c_n'] or 0, 'confirmed_total': _money(agg['c_amt']),
        'rejected_count': agg['r_n'] or 0,
    }


def _cash_json(h):
    orders = []
    for d in h.orders.all():
        so = d.sale_order if d.sale_order_id else None
        orders.append({'id': d.sale_order_id or 0, 'order_no': so.order_no if so else '',
                       'cash': _money(d.cash_collected)})
    rider = h.rider
    return {
        'id': h.pk, 'status': h.status, 'amount': _money(h.amount), 'note': h.note,
        'reject_reason': h.reject_reason,
        'rider': {'id': rider.pk, 'name': rider.name, 'phone': rider.phone or ''},
        'orders': orders,
        'created_at': _iso(h.created_at), 'decided_at': _iso(h.decided_at),
    }


def _cash_qs(vendor):
    """Sirf is vendor ke (receiver='vendor') handovers."""
    return (RiderCashHandover.objects.filter(receiver='vendor', vendor=vendor)
            .select_related('rider').prefetch_related('orders__sale_order'))


@vendor_api(['GET'])
def api_rider_cash(request, profile):
    """GET /api/vendor/rider-cash/?page=1

    summary + pending (page 1 par, sab, naya pehle) + history (confirm / reject, naya pehle, 20 ek page).
    Sirf apne handovers; doosre vendor ya admin ke kabhi nahi."""
    vendor = profile.vendor
    page = _parse_page(request.GET.get('page'))
    qs = _cash_qs(vendor)
    pending = []
    if page == 1:
        pending = [_cash_json(h) for h in qs.filter(status='pending').order_by('-created_at')[:CASH_PENDING_MAX]]
    start = (page - 1) * CASH_HISTORY_PAGE_SIZE
    rows = list(qs.exclude(status='pending').order_by('-created_at')[start:start + CASH_HISTORY_PAGE_SIZE + 1])
    has_more = len(rows) > CASH_HISTORY_PAGE_SIZE
    rows = rows[:CASH_HISTORY_PAGE_SIZE]
    return JsonResponse({
        'ok': True, 'page': page, 'has_more': has_more,
        'summary': _cash_summary(vendor),
        'pending': pending,
        'history': [_cash_json(h) for h in rows],
    })


@vendor_api(['POST'])
def api_rider_cash_action(request, profile, pk, action):
    """POST /api/vendor/rider-cash/<id>/<confirm|reject>/

    body: {amount?: 1500, reason?: '...'}
      amount (optional): jo raqam vendor ne screen par dekhi; handover ki raqam isse alag ho to 409 `changed`
                         (galat raqam confirm na ho).
      reason: reject par zaroori (max 200).
    Doosre vendor ka / admin ka handover -> 404. Pehle hi confirm / reject ho chuka -> 409 `handover`."""
    from ..rider_cash_service import HandoverError, confirm_handover, reject_handover
    if action not in CASH_ACTIONS:
        return _err('Invalid action.', 400, code='bad_action')
    vendor = profile.vendor
    if not RiderCashHandover.objects.filter(pk=pk, receiver='vendor', vendor=vendor).exists():
        return _err('Handover not found.', 404, code='not_found')
    d = _data(request)

    raw_amt = d.get('amount')
    if raw_amt not in (None, ''):
        try:
            seen = Decimal(str(raw_amt).strip().replace(',', '')).quantize(CENT, ROUND_HALF_UP)
            if not seen.is_finite():
                raise ValueError('not a number')
        except Exception:
            return _err('Invalid amount.', 400, code='validation')
        cur = RiderCashHandover.objects.filter(pk=pk).values_list('amount', flat=True).first()
        if cur is None or seen != Decimal(cur).quantize(CENT, ROUND_HALF_UP):
            return _err('The amount has changed. Refresh the list and check again.', 409, code='changed')

    try:
        if action == 'confirm':
            done = confirm_handover(pk, profile.user, vendor=vendor)
            msg = f'Received Rs. {done.amount:,.0f} cash from rider {done.rider.name} (confirmed).'
        else:
            reason = str(d.get('reason') or '').strip()
            if not reason:
                return _err('Enter a reason for rejecting.', 400, code='validation')
            done = reject_handover(pk, profile.user, reason, vendor=vendor)
            msg = f'Handover rejected. The reason was sent to rider {done.rider.name}.'
    except HandoverError as exc:
        return _err(str(exc), 409, code='handover')

    fresh = _cash_qs(vendor).get(pk=pk)
    return JsonResponse({'ok': True, 'message': msg, 'handover': _cash_json(fresh),
                         'summary': _cash_summary(vendor)})
