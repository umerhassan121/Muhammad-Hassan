"""dashboard - part of views_vendor_api (split from the old single file; logic unchanged)."""

import logging

from datetime import datetime, time as dtime, timedelta
from decimal import Decimal
from django.db.models import Count, Sum
from django.http import JsonResponse
from django.utils import timezone
from django.utils.timezone import now
from ...models import Product, RiderCashHandover, SaleOrder, VendorProfile
from ...vendor_commission import vendor_earnings
from ..order_hold import visible_to_vendor
from ..views_vendor_portal import ORDER_TABS, _stock_warehouse
from ..views_vendor_tools import _analytics_data, _stock_rows

from .core import _data, _err, _vendor_json, vendor_api

logger = logging.getLogger('app.customer.views_vendor_api')


DASH_DAYS = 30            # mahina = pichle 30 din (web analytics ka '30 din' wala range)

DASH_LOW_ITEMS = 5        # dashboard par zyada se zyada itne kam-stock products ke naam


def _money(v):
    return round(float(Decimal(v or 0)), 2)


def _hhmm(t):
    return t.strftime('%H:%M') if t else ''


def _store_json(profile):
    """Store Open/Closed ki poori tasveer.

    switch_on  : vendor ne store khula rakha hai (status closed nahi)
    is_open    : customer abhi order de sakta hai (switch + timing + approval, web jaisa `is_open_now`)
    within_hours: timing ke andar? (timing set na ho to hamesha True)
    """
    return {
        'status': profile.store_status,
        'switch_on': profile.store_status != 'closed',
        'is_open': bool(profile.is_open_now),
        'within_hours': bool(profile.is_within_hours),
        'opens_at': _hhmm(profile.opens_at),
        'closes_at': _hhmm(profile.closes_at),
        'location_verified': bool(profile.location_verified),
    }


def _span(days, n):
    """Aakhri n din (aaj tak) ka total sale aur orders (cancelled ke baghair)."""
    rows = days[-n:]
    return {'sales': _money(sum((d['total'] for d in rows), Decimal('0'))),
            'orders': sum(d['orders'] for d in rows)}


def _dash_warnings(profile, store, new_orders, cash, stock, products):
    """App mein dikhane ke liye saaf warnings: {code, level (info/warn/error), text}."""
    w = []
    if store['status'] == 'closed':
        w.append({'code': 'store_closed', 'level': 'error',
                  'text': 'Your store is closed - customers cannot place orders. Use the switch above to open it.'})
    elif not store['within_hours']:
        w.append({'code': 'outside_hours', 'level': 'warn',
                  'text': f"It is currently outside the store hours ({store['opens_at']} - {store['closes_at']}), "
                          'so customers will see the store as closed.'})
    elif store['status'] == 'busy':
        w.append({'code': 'store_busy', 'level': 'info',
                  'text': 'Store is "Busy" - you still receive orders, but customers are told about a delay.'})
    if new_orders:
        w.append({'code': 'new_orders', 'level': 'warn',
                  'text': f'{new_orders} new order is waiting for your response.' if new_orders == 1
                          else f'{new_orders} new orders are waiting for your response.'})
    if cash['count']:
        w.append({'code': 'rider_cash', 'level': 'warn',
                  'text': f"Rider handed over Rs. {cash['amount']:,.0f} in cash - confirmation pending."})
    if stock['out']:
        w.append({'code': 'out_of_stock', 'level': 'error',
                  'text': f"{stock['out']} product is out of stock." if stock['out'] == 1
                          else f"{stock['out']} products are out of stock."})
    if stock['low']:
        w.append({'code': 'low_stock', 'level': 'warn',
                  'text': f"{stock['low']} product is low on stock." if stock['low'] == 1
                          else f"{stock['low']} products are low on stock."})
    if products['rejected']:
        w.append({'code': 'rejected_products', 'level': 'warn',
                  'text': f"{products['rejected']} product was rejected - check the reason, fix it and resubmit."
                          if products['rejected'] == 1 else
                          f"{products['rejected']} products were rejected - check the reasons, fix them and resubmit."})
    if products['pending']:
        w.append({'code': 'pending_products', 'level': 'info',
                  'text': f"{products['pending']} product is awaiting admin approval."
                          if products['pending'] == 1 else
                          f"{products['pending']} products are awaiting admin approval."})
    if not profile.location_verified:
        w.append({'code': 'location_unverified', 'level': 'info',
                  'text': 'Your store location is not verified - once verified, a blue tick appears next to the store name.'})
    return w


@vendor_api(['GET'])
def api_dashboard(request, profile):
    """Vendor ka ek nazar mein poora business.

    Sale/orders `_analytics_data` (web 'Analytics' page) se, earnings `vendor_earnings` (web dashboard) se,
    rating `vendor_rating` se, stock `_stock_rows` se aate hain - sirf vendor=profile.vendor ka data.
    Paisay float (2 decimal); chart purana din pehle, aakhri entry aaj.
    """
    vendor = profile.vendor
    today = timezone.localdate()
    start_date = today - timedelta(days=DASH_DAYS - 1)
    start = timezone.make_aware(datetime.combine(start_date, dtime.min))
    data = _analytics_data(vendor, profile, start_date, today, start)
    days = data['days']

    # --- orders: web ke tabs (Naye / Chal rahe / Mukammal) jaisi ginti, aur status wise
    by_status = dict(visible_to_vendor(SaleOrder.objects.filter(vendor=vendor)).order_by()
                     .values_list('status').annotate(n=Count('id')))
    tabs = {key: sum(by_status.get(s, 0) for s in statuses) for key, (_, statuses) in ORDER_TABS.items()}
    new_orders = by_status.get('pending', 0)

    # --- products
    pc = dict(Product.objects.filter(vendor=vendor).order_by()
              .values_list('approval_status').annotate(n=Count('id')))
    products = {'approved': pc.get('approved', 0), 'pending': pc.get('pending', 0),
                'rejected': pc.get('rejected', 0)}
    products['total'] = sum(products.values())

    # --- stock (web wali `low` shart: approved aur stock <= threshold)
    rows = _stock_rows(vendor, _stock_warehouse())
    low_rows = [r for r in rows if r['low']]
    out_rows = [r for r in low_rows if r['stock'] <= 0]
    short_rows = [r for r in low_rows if r['stock'] > 0]
    stock = {
        'low': len(short_rows), 'out': len(out_rows),
        'items': [{'id': r['product'].pk, 'name': r['product'].name, 'stock': r['stock'], 'out': r['stock'] <= 0}
                  for r in sorted(low_rows, key=lambda r: (r['stock'], r['product'].name))[:DASH_LOW_ITEMS]],
    }

    # --- rider cash (vendor ke confirm ka intezar)
    agg = (RiderCashHandover.objects.filter(receiver='vendor', vendor=vendor, status='pending')
           .aggregate(n=Count('id'), amt=Sum('amount')))
    cash = {'count': agg['n'] or 0, 'amount': _money(agg['amt'])}

    store = _store_json(profile)
    vendor_data = _vendor_json(profile)
    earn = vendor_earnings(vendor)

    return JsonResponse({
        'ok': True,
        'generated_at': now().isoformat(),
        'vendor': vendor_data,
        'store': store,
        'today': _span(days, 1),
        'week': _span(days, 7),
        'month': _span(days, DASH_DAYS),
        'orders': {'new': tabs['new'], 'active': tabs['active'], 'done': tabs['done'],
                   'by_status': by_status, 'cancelled_30d': data['cancelled']},
        'new_orders': new_orders,
        'earnings': {'units': earn['units'], 'sales': _money(earn['sales']),
                     'commission': _money(earn['commission']), 'payable': _money(earn['payable'])},
        'commission_percent': vendor_data['commission_percent'],
        'rating': {'avg': vendor_data['rating'], 'count': vendor_data['rating_count']},
        'products': products,
        'stock': stock,
        'rider_cash': cash,
        'chart': [{'date': d['date'].isoformat(), 'label': d['date'].strftime('%a'),
                   'sales': _money(d['total']), 'orders': d['orders']} for d in days[-7:]],
        'warnings': _dash_warnings(profile, store, new_orders, cash, stock, products),
    })


_TRUE = (True, 1, '1', 'true', 'yes', 'on', 'open')

_FALSE = (False, 0, '0', 'false', 'no', 'off', 'closed')


@vendor_api(['POST'])
def api_store_open(request, profile):
    """Store Open/Closed switch. Body: {open: true|false}.

    open=true  -> store khul gaya (agar 'busy' tha to busy hi rehta hai: store khula hi hai)
    open=false -> store band (customer is store se order nahi de sakta)
    Sirf `store_status` badalta hai (VendorProfile ka purana field, koi migration nahi).
    """
    d = _data(request)
    raw = d.get('open')
    if isinstance(raw, str):
        raw = raw.strip().lower()
    if raw in _TRUE:
        status = 'busy' if profile.store_status == 'busy' else 'open'
    elif raw in _FALSE:
        status = 'closed'
    else:
        return _err('Send true or false for open.')
    if status != profile.store_status:
        VendorProfile.objects.filter(pk=profile.pk).update(store_status=status)
        profile.store_status = status
        logger.info('Shopkeeper %s store_status -> %s (app)', profile.pk, status)
    msg = 'Store is open - customers can now place orders.' if status != 'closed' \
        else 'Store is closed - you will not receive new orders.'
    if status != 'closed' and not profile.is_within_hours:
        msg = 'Store is open, but it is outside your opening hours - customers will see it as closed.'
    return JsonResponse({'ok': True, 'message': msg, 'store': _store_json(profile),
                         'vendor': _vendor_json(profile)})
