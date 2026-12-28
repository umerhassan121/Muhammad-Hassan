"""orders - part of views_vendor_api (split from the old single file; logic unchanged)."""

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.utils.timezone import now
from ...models import SaleOrder
from .. import store_orders
from ..order_hold import visible_to_vendor
from ..views_vendor_portal import ORDER_TABS

from .core import _data, _err, vendor_api
from .dashboard import _money


ORDERS_PAGE_SIZE = 20

ORDER_ITEMS_PREVIEW = 3

PREP_OPTIONS = [10, 20, 30, 45]          # app ke chips (server 1-600 minute tak maanta hai)

ORDER_ACTIONS = store_orders.VENDOR_ACTIONS      # accept | reject | ready | delivered


def _tab_of_status(status):
    for key, (_, statuses) in ORDER_TABS.items():
        if status in statuses:
            return key
    return 'done'


def _qty(v):
    try:
        q = float(v or 0)
    except (TypeError, ValueError):
        return 0
    return int(q) if q == int(q) else round(q, 3)


def _order_delivery(o):
    """Rider / delivery ki chhoti info (na ho to None). Reverse OneToOne na ho to exception se bachao."""
    try:
        d = o.delivery_info
    except ObjectDoesNotExist:
        return None
    rider = d.rider
    return {
        'type': d.delivery_type,
        'status': d.status,
        'rider_name': (rider.name if rider else d.rider_name) or '',
        'rider_phone': (rider.phone if rider else d.rider_contact) or '',
    }


def _order_allowed_actions(order):
    """Is waqt kaun se actions ho sakte hain (web ke buttons jaisa: status `ACTIONS` ke `allowed_from` mein ho)."""
    acts = [a for a, (allowed_from, _new) in store_orders.ACTIONS.items() if order.status in allowed_from and a in ORDER_ACTIONS]
    if 'delivered' in acts and store_orders.vendor_delivered_blocked(order):
        acts.remove('delivered')        # rider assign hai: delivered rider karega (vendor app ka button chhup jata hai)
    return acts


def _order_json(o):
    """Ek order ka JSON. Items `prefetch_related('items__product')` se aane chahiye (N+1 na ho)."""
    items = list(o.items.all())
    method = (o.payment_method or 'cod').strip().lower() or 'cod'
    is_cod = method == 'cod'
    cust = o.customer
    preview = [{'name': (i.product.name if i.product_id else ''), 'qty': _qty(i.qty),
                'price': _money(i.price), 'total': _money(i.total_amt)} for i in items[:ORDER_ITEMS_PREVIEW]]
    return {
        'id': o.pk,
        'order_no': o.order_no,
        'status': o.status,
        'status_label': o.get_status_display(),
        'tab': _tab_of_status(o.status),
        'created_at': o.order_date.isoformat() if o.order_date else '',
        'customer': {'name': cust.name or '', 'phone': cust.contact_number or '', 'address': o.ship_address() or cust.address or ''},
        'items_count': len(items),
        'items_qty': _qty(sum(float(i.qty or 0) for i in items)),
        'items_preview': preview,
        'items_more': max(0, len(items) - ORDER_ITEMS_PREVIEW),
        'subtotal': _money(o.total_after_discount()),
        'delivery_fee': _money(o.delivery_fee),
        'discount': _money(o.discount_value),
        'total': _money(store_orders.order_payable_total(o)),
        'payment': {'method': method, 'is_cod': is_cod, 'label': 'COD' if is_cod else 'Online'},
        'notes': (o.notes or '').strip(),
        'prep_minutes': o.prep_minutes,
        'reject_reason': o.reject_reason or '',
        'responded_at': o.vendor_responded_at.isoformat() if o.vendor_responded_at else None,
        'delivery': _order_delivery(o),
        'actions': _order_allowed_actions(o),
    }


def _tab_counts(vendor):
    by_status = dict(visible_to_vendor(SaleOrder.objects.filter(vendor=vendor)).order_by()
                     .values_list('status').annotate(n=Count('id')))
    return {key: sum(by_status.get(s, 0) for s in statuses) for key, (_, statuses) in ORDER_TABS.items()}


def _parse_page(raw):
    try:
        return max(1, min(int(raw), 10000))
    except (TypeError, ValueError):
        return 1


@vendor_api(['GET'])
def api_orders(request, profile):
    """GET /api/vendor/orders/?tab=new|active|done&page=1&q=

    Web `vendor_orders` jaisa: Naye (purana pehle), Chal rahe / Mukammal (naya pehle). Ghalat tab -> 'new'.
    q: order no, customer ka naam ya phone. Page 20 orders ka; `has_more` se agla page.
    """
    vendor = profile.vendor
    tab = request.GET.get('tab', 'new')
    if tab not in ORDER_TABS:
        tab = 'new'
    page = _parse_page(request.GET.get('page'))
    q = (request.GET.get('q') or '').strip()[:60]

    qs = visible_to_vendor(SaleOrder.objects.filter(vendor=vendor, status__in=ORDER_TABS[tab][1]))
    if q:
        qs = qs.filter(Q(order_no__icontains=q) | Q(customer__name__icontains=q)
                       | Q(customer__contact_number__icontains=q))
    qs = (qs.select_related('customer', 'delivery_info__rider').prefetch_related('items__product')
          .order_by('order_date' if tab == 'new' else '-order_date', 'pk'))
    start = (page - 1) * ORDERS_PAGE_SIZE
    rows = list(qs[start:start + ORDERS_PAGE_SIZE + 1])
    has_more = len(rows) > ORDERS_PAGE_SIZE
    rows = rows[:ORDERS_PAGE_SIZE]

    counts = _tab_counts(vendor)
    return JsonResponse({
        'ok': True,
        'generated_at': now().isoformat(),
        'tab': tab,
        'page': page,
        'has_more': has_more,
        'q': q,
        'counts': counts,
        'tabs': [{'key': k, 'label': v[0], 'count': counts[k]} for k, v in ORDER_TABS.items()],
        'orders': [_order_json(o) for o in rows],
        'reject_reasons': [{'code': c, 'label': l} for c, l in store_orders.REJECT_REASONS],
        'prep_options': PREP_OPTIONS,
    })


def _parse_prep(raw):
    """Tayyari ka time (minute). Khali -> None. Ghalat/range se bahar -> OrderActionError (web jaisa message)."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, str):
        raw = raw.strip()
        if not raw:
            return None
    try:
        if isinstance(raw, float):
            if raw != int(raw):
                raise ValueError
            prep = int(raw)
        else:
            prep = int(raw)
    except (TypeError, ValueError, OverflowError):
        raise store_orders.OrderActionError('Enter the preparation time in minutes.')
    if not 1 <= prep <= 600:
        raise store_orders.OrderActionError('Enter a preparation time between 1 and 600 minutes.')
    return prep


@vendor_api(['POST'])
def api_order_action(request, profile, pk, action):
    """POST /api/vendor/orders/<id>/<action>/   action: accept | reject | ready | delivered

    Body (JSON): accept -> {prep_minutes?}   reject -> {reason_code, reason_note?}
    `transaction.atomic` + `select_for_update`: ek hi order par do phone se action aaye to ek hi chalta hai,
    doosre ko 409 + saaf message (aur order ki taza haalat). Doosre vendor ka order -> 404.
    """
    if action not in ORDER_ACTIONS:
        return _err('Invalid action.', 400, code='bad_action')
    d = _data(request)
    try:
        with transaction.atomic():
            order = visible_to_vendor(SaleOrder.objects.select_for_update().filter(pk=pk, vendor=profile.vendor)).first()
            if order is None:
                return _err('Order not found.', 404, code='not_found')
            prep = _parse_prep(d.get('prep_minutes')) if action == 'accept' else None
            if action == 'delivered':
                store_orders.ensure_vendor_can_deliver(order)
            store_orders.apply_vendor_action(
                order, action, user=profile.user, prep_minutes=prep,
                reason_code=str(d.get('reason_code') or ''), reason_note=str(d.get('reason_note') or ''))
    except store_orders.OrderActionError as exc:
        out = {'ok': False, 'error': str(exc), 'message': str(exc), 'code': 'conflict'}
        fresh = (visible_to_vendor(SaleOrder.objects.filter(pk=pk, vendor=profile.vendor))
                 .select_related('customer', 'delivery_info__rider').prefetch_related('items__product').first())
        if fresh is not None:
            out['order'] = _order_json(fresh)
        return JsonResponse(out, status=409)

    done = {
        'accept': f'Order #{order.order_no} accepted.',
        'reject': f'Order #{order.order_no} rejected. The customer has been told the reason.',
        'ready': f'Order #{order.order_no} is ready.',
        'delivered': f'Order #{order.order_no} delivered.',
    }[action]
    order = (SaleOrder.objects.filter(pk=order.pk).select_related('customer', 'delivery_info__rider')
             .prefetch_related('items__product').first())
    return JsonResponse({'ok': True, 'message': done, 'order': _order_json(order),
                         'next_tab': _tab_of_status(order.status), 'counts': _tab_counts(profile.vendor)})


@vendor_api(['GET'])
def api_orders_poll(request, profile):
    """Halka: naye (pending) orders ki ginti + sab se naya order id. App khula ho to 20-30 sec mein poochti hai."""
    new = visible_to_vendor(SaleOrder.objects.filter(vendor=profile.vendor, status='pending'))
    latest = new.order_by('-id').values_list('id', flat=True).first() or 0
    return JsonResponse({'ok': True, 'new': new.count(), 'latest_id': latest})
