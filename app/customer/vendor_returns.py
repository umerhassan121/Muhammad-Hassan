"""Sale wapsi (SaleRetrnItem) se vendor ka kitna hissa aur kitni sales wapas hoti hain.

Sirf parhta hai. Statement, balance, payout hold aur profit sab yahi function istemal karte hain.
- Har wapas unit ka hissa usi invoice se: (batch cost + options extra) / bike hue units.
- Ek invoice ke item par bike hue units se zyada wapsi nahi ginte (jaise partial wapsi ke baad bill void).
- Us order par vendor ki deal thi to wapas maal ke hisse ka discount dobara nahi katta.
- Muddat wapsi ki tareekh se lagti hai, purani bikri ki tareekh se nahi.
"""
from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.utils import timezone

CENT = Decimal('0.01')
ZERO = Decimal('0')
_MUL = DecimalField(max_digits=18, decimal_places=4)


def _day_start(d):
    return timezone.make_aware(datetime.combine(d, time.min))


def _dec(v):
    return Decimal(str(v or 0))


def returned_totals(vendor, start=None, end=None, sale_since=None, sale=None):
    """start/end: wapsi ki tareekh (end din samet). sale_since / sale: kis bikri ki wapsi.
    Return: {'units', 'sales', 'payable', 'products': {product_id: {'units', 'payable'}}}"""
    from app.models import OrderDeal, SaleItem, SaleItemBatchUsage, SaleRetrnItem

    rows = SaleRetrnItem.objects.filter(product__vendor=vendor, sale_return__sale__isnull=False)
    if sale is not None:
        rows = rows.filter(sale_return__sale=sale)
    if sale_since is not None:
        rows = rows.filter(sale_return__sale__sale_date__gt=sale_since)
    rows = list(rows.order_by('sale_return__sale_return_date', 'id').values_list(
        'sale_return__sale_id', 'product_id', 'qty', 'sale_return__sale_return_date'))
    result = {'units': ZERO, 'sales': Decimal('0.00'), 'payable': Decimal('0.00'), 'products': {}}
    if not rows:
        return result

    sale_ids = {r[0] for r in rows}
    items = SaleItem.objects.filter(sale_id__in=sale_ids, product__vendor=vendor)
    sold = {(r['sale_id'], r['product_id']): r for r in items.values('sale_id', 'product_id').annotate(
        units=Sum('qty'), value=Sum('total_amt'),
        extra=Sum(ExpressionWrapper(F('qty') * F('options_extra_share'), output_field=_MUL)))}
    cost = {(r['sale_item__sale_id'], r['sale_item__product_id']): r['t'] for r in
            SaleItemBatchUsage.objects.filter(sale_item__in=items)
            .values('sale_item__sale_id', 'sale_item__product_id')
            .annotate(t=Sum(ExpressionWrapper(F('qty') * F('cost_price'), output_field=_MUL)))}
    deals = {r['order__converted_to_sale']: r['t'] for r in OrderDeal.objects.filter(
        vendor=vendor, order__converted_to_sale_id__in=sale_ids,
        order__status__in=('delivered', 'invoiced', 'partially_delivered'))
        .values('order__converted_to_sale').annotate(t=Sum('amount'))}
    gross = defaultdict(Decimal)
    for (sale_id, _pid), r in sold.items():
        gross[sale_id] += _dec(r['value'])

    first = _day_start(start) if start is not None else None
    last = _day_start(end + timedelta(days=1)) if end is not None else None
    used = defaultdict(Decimal)
    sales = payable = ZERO
    products = defaultdict(lambda: {'units': ZERO, 'payable': ZERO})
    for sale_id, pid, qty, when in rows:
        line = sold.get((sale_id, pid))
        if not line:
            continue
        total = _dec(line['units'])
        qty = min(_dec(qty), total - used[(sale_id, pid)])
        if total <= 0 or qty <= 0:
            continue
        used[(sale_id, pid)] += qty          # muddat se bahar wali wapsi bhi limit mein ginti hai
        if (first and when < first) or (last and when >= last):
            continue
        value = _dec(line['value']) * qty / total
        share = (_dec(cost.get((sale_id, pid))) + _dec(line['extra'])) * qty / total
        deal = _dec(deals.get(sale_id)) * value / gross[sale_id] if gross[sale_id] else ZERO
        sales += value - deal
        payable += share - deal
        result['units'] += qty
        products[pid]['units'] += qty
        products[pid]['payable'] += share
    result['sales'] = sales.quantize(CENT, ROUND_HALF_UP)
    result['payable'] = payable.quantize(CENT, ROUND_HALF_UP)
    result['products'] = dict(products)
    return result
