"""marketing - Phase V-C (web parity Step 8): vendor Marketing + Money, JSON mein.

Web ka wahi logic reuse hota hai (naya hisaab nahi, koi migration nahi). PAISE ka hisaab sirf server par:
- Deals       -> views_vendor_deals (DURATIONS, limits) + deals.py            (flag: vendor_deals_enabled)
- Promote     -> sponsored.py (settings, status, report, budget)               (flag: shop_sponsored_enabled)
- Performance -> views_vendor_performance.perf_metrics + utils/vendor_perf_rules.py
- Payouts     -> payout_requests.py (withdrawable, save_account, create/cancel) (flag: vendor_payout_request_enabled)
- Statements  -> vendor_statement.py (build_statement, render_pdf)

Routes (urls_api.py): deals/, deals/<id>/end/, promote/, performance/, payouts/, statements/, statements/pdf/.
Payouts ki POST (request / cancel) mein `request_key` aata hai: ek hi key do dafa aaye to doosri dafa naya request nahi banta
(double-tap / retry par paise do dafa nahi nikalte).
"""

import logging
import re
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.utils import timezone

from ...models import Product, SaleOrder, StoreDeal, StoreDealItem, StoreSponsorship, VendorProfile
from ...shop_flags import shop_flag
from ...utils import vendor_perf_rules as rules
from .. import deals as deals_logic
from .. import payout_requests
from .. import sponsored
from .. import vendor_statement as vs
from ..payout_requests import PayoutError
from ..views_vendor_deals import COMBO_MAX_QTY, DURATIONS, _dec, _sell_price
from ..views_vendor_performance import _reason_label, perf_metrics
from ..views_vendor_tools import _day_start, _report_range
from .core import _data, _err, _media_url, vendor_api
from .dashboard import _money

logger = logging.getLogger('app.customer.views_vendor_api')

_KEY_RE = re.compile(r'^[A-Za-z0-9_-]{8,64}$')


def _flag_off(name, msg=None):
    if shop_flag(name):
        return None
    return _err(msg or 'This section is currently unavailable.', 403, code='flag_off')


def _iso(dt):
    return dt.isoformat() if dt else ''


def _once(profile, scope, key, ttl=300):
    """Retry / double-tap guard: (scope, key) pehli dafa aaye to True. key na ho ya ghalat ho to bhi True (server ke apne rules chalte hain)."""
    key = str(key or '')
    if not _KEY_RE.match(key):
        return True
    try:
        return cache.add(f'vendor_api_once:{scope}:{profile.pk}:{key}', 1, ttl)
    except Exception:
        return True


# =====================================================================
# Deals
# =====================================================================
def _deal_json(d, now):
    return {
        'id': d.pk, 'kind': d.kind, 'title': d.title, 'text': deals_logic.describe(d),
        'percent': _money(d.percent) if d.percent is not None else None,
        'combo_price': _money(d.combo_price) if d.combo_price is not None else None,
        'starts_at': _iso(d.starts_at), 'ends_at': _iso(d.ends_at),
        'running': bool(d.is_running(now)), 'is_active': bool(d.is_active),
        'items': [{'product_id': it.product_id, 'name': it.product.name, 'qty': it.qty} for it in d.items.all()],
    }


def _deals_payload(profile):
    now = timezone.now()
    deals = list(profile.deals.prefetch_related('items__product')[:60])
    running = [d for d in deals if d.is_running(now)]
    others = [d for d in deals if not d.is_running(now)][:10]
    products = Product.objects.filter(vendor=profile.vendor, approval_status='approved', is_active=True).order_by('name')
    return {
        'ok': True,
        'running': [_deal_json(d, now) for d in running],
        'others': [_deal_json(d, now) for d in others],
        'products': [{'id': p.pk, 'name': p.name, 'price': _money(_sell_price(p)), 'image': _media_url(p.image)}
                     for p in products],
        'durations': [{'hours': h, 'label': t} for h, t in DURATIONS],
        'limits': {'max_active': deals_logic.MAX_ACTIVE_PER_VENDOR, 'max_flash': int(deals_logic.MAX_FLASH_PERCENT),
                   'combo_max_qty': COMBO_MAX_QTY},
    }


def _create_deal(profile, d):
    """Web `_create` jaisi checks; galti par ValueError(message). Kamyab par naya StoreDeal."""
    vendor = profile.vendor
    kind = d.get('kind')
    if kind not in ('bogo', 'combo', 'flash'):
        raise ValueError('Choose the deal type.')
    now = timezone.now()
    active = sum(1 for x in profile.deals.filter(is_active=True) if x.is_running(now))
    if active >= deals_logic.MAX_ACTIVE_PER_VENDOR:
        raise ValueError(f'Only {deals_logic.MAX_ACTIVE_PER_VENDOR} deals can run at a time. End one first.')
    raw_ids = d.get('product_ids') or []
    if not isinstance(raw_ids, (list, tuple)):
        raw_ids = str(raw_ids).split(',')
    ids = []
    for v in raw_ids:
        try:
            ids.append(int(v))
        except (TypeError, ValueError):
            continue
    products = {p.pk: p for p in Product.objects.filter(vendor=vendor, approval_status='approved',
                                                        is_active=True, pk__in=ids)}
    chosen = [products[i] for i in dict.fromkeys(ids) if i in products]
    try:
        hours = int(d.get('duration') or 0)
    except (TypeError, ValueError):
        hours = 0
    if hours not in dict(DURATIONS) and hours != 0:
        hours = 0
    ends_at = now + timedelta(hours=hours) if hours else None

    percent = combo_price = None
    qtys = {}
    if kind == 'bogo':
        if len(chosen) != 1:
            raise ValueError('Choose exactly one product for Buy 1 Get 1.')
        title = f'Buy 1 Get 1 Free: {chosen[0].name}'[:80]
    elif kind == 'flash':
        if not chosen:
            raise ValueError('Choose at least one product.')
        percent = _dec(str(d.get('percent') if d.get('percent') is not None else ''))
        if percent is None or percent < 1 or percent > deals_logic.MAX_FLASH_PERCENT:
            raise ValueError(f'Enter a discount between 1 and {int(deals_logic.MAX_FLASH_PERCENT)} percent.')
        if not ends_at:
            raise ValueError('A flash sale needs an end time. Choose a duration.')
        title = f'Flash sale {percent.normalize():f}% off'[:80]
    else:
        if len(chosen) < 2:
            raise ValueError('Choose at least two products for a combo.')
        title = ' '.join(str(d.get('title') or '').split())[:60]
        if not title:
            raise ValueError('Enter the combo name.')
        raw_q = d.get('qtys') if isinstance(d.get('qtys'), dict) else {}
        for p in chosen:
            try:
                q = int(raw_q.get(str(p.pk), raw_q.get(p.pk, 1)) or 1)
            except (TypeError, ValueError):
                q = 1
            qtys[p.pk] = min(max(q, 1), COMBO_MAX_QTY)
        combo_price = _dec(str(d.get('combo_price') if d.get('combo_price') is not None else ''))
        regular = sum((_sell_price(p) * qtys[p.pk] for p in chosen), Decimal('0'))
        if combo_price is None or combo_price <= 0 or combo_price >= regular:
            raise ValueError(f'The combo price must be lower than the regular total (about Rs {regular:,.0f}).')
    with transaction.atomic():
        deal = StoreDeal.objects.create(profile=profile, kind=kind, title=title, percent=percent,
                                        combo_price=combo_price, starts_at=now, ends_at=ends_at)
        StoreDealItem.objects.bulk_create(
            [StoreDealItem(deal=deal, product=p, qty=qtys.get(p.pk, 1)) for p in chosen])
    return deal


@vendor_api(['GET', 'POST'])
def api_deals(request, profile):
    """GET: chalti + purani deals + products. POST {kind: bogo|combo|flash, product_ids, duration(hours), percent, title, combo_price, qtys, request_key}."""
    off = _flag_off('vendor_deals_enabled')
    if off:
        return off
    if request.method == 'GET':
        return JsonResponse(_deals_payload(profile))
    d = _data(request)
    if not _once(profile, 'deal', d.get('request_key')):
        return _err('This deal has already been created. Please refresh the list.', 409, code='duplicate')
    try:
        _create_deal(profile, d)
    except ValueError as exc:
        return _err(str(exc), 400, code='bad_deal')
    except Exception:
        logger.exception('shopkeeper api deal create failed')
        return _err('Something went wrong. Please try again.', 500)
    out = _deals_payload(profile)
    out['message'] = 'Deal is live. Customers will see it on the store page and in the cart.'
    return JsonResponse(out)


@vendor_api(['POST'])
def api_deal_end(request, profile, pk):
    off = _flag_off('vendor_deals_enabled')
    if off:
        return off
    deal = StoreDeal.objects.filter(pk=pk, profile=profile).first()
    if deal is None:
        return _err('Deal not found.', 404, code='not_found')
    deal.is_active = False
    deal.save(update_fields=['is_active'])
    out = _deals_payload(profile)
    out['message'] = 'Deal ended.'
    return JsonResponse(out)


# =====================================================================
# Promote (sponsored store)
# =====================================================================
def _spons_json(sp):
    if sp is None:
        return None
    return {'id': sp.pk, 'status': sp.status, 'status_label': sp.get_status_display(),
            'requested_at': _iso(sp.requested_at), 'starts_on': str(sp.starts_on or ''),
            'ends_on': str(sp.ends_on or ''), 'amount': _money(sp.amount),
            'daily_budget': _money(sp.daily_budget)}


def _promote_payload(profile, days):
    cfg = sponsored.sponsored_settings()
    st = sponsored.vendor_status(profile)
    rep = sponsored.report(profile, days=days)
    today = sponsored.today_spend(profile)

    def row(r):
        return {'day': str(r.get('day', 'TOTAL')), 'impressions': int(r['impressions'] or 0), 'clicks': int(r['clicks'] or 0),
                'ctr': r['ctr'], 'orders': int(r['orders'] or 0), 'order_value': _money(r['order_value']),
                'spend': _money(r['spend']),
                'cost_per_order': _money(r['cost_per_order']) if r['cost_per_order'] is not None else None}
    return {
        'ok': True,
        'config': {'price': _money(cfg['price']), 'days': cfg['days'], 'cpc': _money(cfg['cpc']),
                   'min_budget': _money(cfg['min_budget']), 'max_slots': cfg['max_slots']},
        'running': _spons_json(st['running']), 'pending': _spons_json(st['pending']),
        'history': [_spons_json(s) for s in profile.sponsorships.exclude(status='pending')[:10]],
        'today': ({'spent': _money(today['spent']), 'budget': _money(today['budget']),
                   'exhausted': today['exhausted']} if today else None),
        'report': {'days': rep['days'], 'start': str(rep['start']), 'end': str(rep['end']),
                   'rows': [row(r) for r in rep['rows']], 'total': row(rep['total'])},
    }


def _days_param(request):
    try:
        return min(max(int(request.GET.get('days', 30)), 1), 365)
    except (TypeError, ValueError):
        return 30


@vendor_api(['GET', 'POST'])
def api_promote(request, profile):
    """GET ?days=30: halat + report. POST {action: request|budget, daily_budget, request_key}."""
    cfg = sponsored.sponsored_settings()
    if not cfg['enabled']:
        return _err('Sponsored stores are not available right now.', 403, code='flag_off')
    if request.method == 'GET':
        return JsonResponse(_promote_payload(profile, _days_param(request)))
    d = _data(request)
    action = str(d.get('action') or 'request')
    try:
        budget = sponsored.clean_budget(d.get('daily_budget'), cfg)
    except ValueError as exc:
        return _err(str(exc), 400, code='bad_budget')
    if action == 'budget':
        st = sponsored.vendor_status(profile)
        target = st['running'] or st['pending']
        if not target:
            return _err('There is no running or pending promotion to set a budget on.', 409, code='no_promotion')
        target.daily_budget = budget
        target.save(update_fields=['daily_budget'])
        msg = 'Daily budget saved.' if budget else 'Daily budget limit removed.'
    elif action == 'request':
        if not _once(profile, 'promote', d.get('request_key')):
            return _err('This request has already been submitted. Please refresh the screen.', 409, code='duplicate')
        try:
            with transaction.atomic():
                st = sponsored.vendor_status(profile)
                if st['pending']:
                    return _err('We already have your request. It will start once payment is received.', 409, code='pending')
                if st['running']:
                    return _err('Your promotion is already running.', 409, code='running')
                StoreSponsorship.objects.create(profile=profile, amount=cfg['price'], daily_budget=budget)
                from django.contrib.auth.models import User
                from ..store_orders import _notify
                for admin in User.objects.filter(is_superuser=True, is_active=True):
                    _notify(admin, f'📣 Sponsored store request: {profile.business_name}',
                            f'Rs. {cfg["price"]:,.0f} for {cfg["days"]} days. Collect payment, then Activate in '
                            'Admin > Store Sponsorships.', '/admin/app/storesponsorship/', 'info')
        except Exception:
            logger.exception('shopkeeper api promote error')
            return _err('Something went wrong. Please try again.', 500)
        msg = 'Request sent. Send the payment to the shop; your store will move up as soon as it is confirmed.'
    else:
        return _err('Invalid action.', 400, code='bad_action')
    out = _promote_payload(profile, _days_param(request))
    out['message'] = msg
    return JsonResponse(out)


# =====================================================================
# Performance
# =====================================================================
def _perf_json(m, prev, label, tone, delta_keys=True):
    return dict(m, score_label=label, score_tone=tone,
                prep_promised_text=rules.fmt_minutes(m['prep_promised_min']),
                prep_actual_text=rules.fmt_minutes(m['prep_actual_min']),
                score_delta=rules.delta(m['score'], prev['score']),
                accept_delta=rules.delta(m['accept_rate'], prev['accept_rate']),
                cancel_delta=rules.delta(m['cancel_rate'], prev['cancel_rate']))


@vendor_api(['GET'])
def api_performance(request, profile):
    """GET ?range=today|7d|30d|month|custom&from=&to= : store quality score + metrics (web wala hi hisaab)."""
    vendor = profile.vendor
    key, start, end = _report_range(request)
    a, b = _day_start(start), _day_start(end + timedelta(days=1))
    now_m = perf_metrics(vendor, a, b)
    span = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span - 1)
    prev_m = perf_metrics(vendor, _day_start(prev_start), _day_start(prev_end + timedelta(days=1)))
    reasons = Counter(_reason_label(r) for r in SaleOrder.objects.filter(
        vendor=vendor, order_date__gte=a, order_date__lt=b, status='cancelled',
        vendor_responded_at__isnull=False).exclude(reject_reason='').values_list('reject_reason', flat=True))
    label, tone = rules.score_label(now_m['score'])
    return JsonResponse({
        'ok': True, 'range': key, 'start': str(start), 'end': str(end),
        'metrics': _perf_json(now_m, prev_m, label, tone), 'prev_orders': prev_m['orders'],
        'top_reasons': [{'label': k, 'n': v} for k, v in reasons.most_common(3)],
        'tips': list(rules.tips(now_m)), 'min_orders': rules.MIN_ORDERS, 'grace_min': rules.PREP_GRACE_MIN,
    })


# =====================================================================
# Payouts (nikalwana)
# =====================================================================
def _req_json(r):
    return {'id': r.pk, 'amount': _money(r.amount), 'method': r.method, 'method_label': r.get_method_display(),
            'account_title': r.account_title, 'account_no': r.account_no, 'note': r.note,
            'status': r.status, 'status_label': r.get_status_display(), 'reject_reason': r.reject_reason,
            'requested_at': _iso(r.requested_at), 'reviewed_at': _iso(r.reviewed_at)}


def _payouts_payload(profile):
    profile = VendorProfile.objects.get(pk=profile.pk)
    w = payout_requests.withdrawable(profile.vendor)
    return {
        'ok': True,
        'wallet': {k: (_money(v) if isinstance(v, Decimal) else v) for k, v in w.items()},
        'account': {'method': profile.payout_method, 'title': profile.payout_account_title,
                    'number': profile.payout_account_no,
                    'is_set': bool(profile.payout_method and profile.payout_account_title and profile.payout_account_no)},
        'methods': [{'key': k, 'label': v} for k, v in VendorProfile.PAYOUT_METHODS],
        'requests': [_req_json(r) for r in profile.vendor.payout_requests.all()[:30]],
    }


@vendor_api(['GET', 'POST'])
def api_payouts(request, profile):
    """GET: wallet (balance / roka hua / nikal sakte hain) + account + history.
    POST {action: save_account|request|cancel}:
      save_account: method, account_title, account_no, password (password dobara zaroori)
      request: amount, note?, request_key (double-tap guard)       cancel: request_id
    """
    off = _flag_off('vendor_payout_request_enabled', 'Payout requests are currently closed. Please contact the admin.')
    if off:
        return off
    if request.method == 'GET':
        return JsonResponse(_payouts_payload(profile))
    d = _data(request)
    action = str(d.get('action') or '')
    try:
        if action == 'save_account':
            if not (profile.parent.user if profile.parent_id else profile.user).check_password(str(d.get('password') or '')):
                raise PayoutError('Incorrect password. Enter your password to change the account.')
            payout_requests.save_account(profile, str(d.get('method') or ''), d.get('account_title', ''),
                                         d.get('account_no', ''))
            msg = 'Payout account saved.'
        elif action == 'request':
            if not _once(profile, 'payout', d.get('request_key'), ttl=600):
                raise PayoutError('This request has already been submitted. Check the history.')
            req = payout_requests.create_request(profile, d.get('amount', ''), d.get('note', ''))
            msg = f'Request sent: Rs {req.amount:,.2f}. The admin will process the payment soon.'
        elif action == 'cancel':
            try:
                rid = int(d.get('request_id'))
            except (TypeError, ValueError):
                raise PayoutError('Request not found.')
            payout_requests.cancel_request(profile, rid)
            msg = 'Request cancelled.'
        else:
            raise PayoutError('Invalid action.')
    except PayoutError as exc:
        return _err(str(exc), 400, code='payout')
    except Exception:
        logger.exception('shopkeeper api payout failed (vendor=%s)', profile.vendor_id)
        return _err('Something went wrong. Please try again.', 500)
    out = _payouts_payload(profile)
    out['message'] = msg
    return JsonResponse(out)


# =====================================================================
# Statements
# =====================================================================
def _statement_range(request):
    """(start, end) ya None. Web `_range_from_request` jaisa: ?month=YYYY-MM ya ?from=&to=."""
    today = timezone.localdate()
    month = (request.GET.get('month') or '').strip()
    if month:
        try:
            y, m = month.split('-')
            start, end = vs.month_range(int(y), int(m))
        except (ValueError, TypeError):
            return None
    else:
        def p(t):
            try:
                return datetime.strptime((t or '').strip(), '%Y-%m-%d').date()
            except ValueError:
                return None
        start, end = p(request.GET.get('from')), p(request.GET.get('to'))
        if not start or not end:
            return None
    if start > end:
        start, end = end, start
    end = min(end, today)
    if start > end or (end - start).days + 1 > vs.MAX_RANGE_DAYS:
        return None
    return start, end


def _stmt_json(st):
    return {
        'number': st['number'], 'start': str(st['start']), 'end': str(st['end']),
        'orders_delivered': st['orders_delivered'], 'orders_cancelled': st['orders_cancelled'],
        'units': float(st['units'] or 0), 'gross': _money(st['gross']), 'deals': _money(st['deals']),
        'returns': _money(st['returns']), 'sales': _money(st['sales']), 'commission_pct': float(st['commission_pct']),
        'commission': _money(st['commission']), 'vat_pct': float(st['vat_pct']), 'vat': _money(st['vat']),
        'payable': _money(st['payable']), 'net': _money(st['net']), 'opening': _money(st['opening']),
        'paid': _money(st['paid']), 'closing': _money(st['closing']), 'has_activity': bool(st['has_activity']),
        'payouts': [{'at': _iso(p.paid_at), 'amount': _money(p.amount), 'reference': p.reference_no or ''}
                    for p in st['payouts']],
    }


@vendor_api(['GET'])
def api_statements(request, profile):
    """GET: pichhle 12 mahine (has_data ke saath). GET ?month=YYYY-MM ya ?from=&to= : us muddat ka poora statement (JSON)."""
    if request.GET.get('month') or request.GET.get('from') or request.GET.get('to'):
        rng = _statement_range(request)
        if rng is None:
            return _err('Invalid dates (maximum 1 year, up to today).', 400, code='bad_range')
        return JsonResponse({'ok': True, 'statement': _stmt_json(vs.build_statement(profile, *rng))})
    months = []
    for m in vs.recent_months(12):
        months.append({'key': m['key'], 'label': m['label'], 'start': str(m['start']), 'end': str(m['end']),
                       'has_data': vs.build_statement(profile, m['start'], m['end'])['has_activity']})
    return JsonResponse({'ok': True, 'months': months, 'today': str(timezone.localdate()),
                         'vat_pct': float(vs.vat_percent().normalize())})


@vendor_api(['GET'])
def api_statement_pdf(request, profile):
    """GET ?month=YYYY-MM ya ?from=&to= -> PDF file (app se share)."""
    rng = _statement_range(request)
    if rng is None:
        return _err('Invalid dates (maximum 1 year, up to today).', 400, code='bad_range')
    try:
        st = vs.build_statement(profile, *rng)
        pdf = vs.render_pdf(st)
    except Exception:
        logger.exception('shopkeeper api statement pdf failed (vendor=%s)', profile.pk)
        return _err('Could not generate the statement. Please try again.', 500)
    resp = HttpResponse(pdf, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{st["number"]}.pdf"'
    return resp
