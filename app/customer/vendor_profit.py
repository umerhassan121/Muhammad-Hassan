"""Vendor ka profit: aap ka hissa - bike hue maal ki khareed - kharch. Sirf parhta hai, kuch nahi badalta.

- "Aap ka hissa" wahi `vendor_statement._period_totals` (VAT kaat kar) hai jo statement mein aata hai.
- Khareed qeemat = us item ki sab purchases (period ke aakhir tak, cancel chhor kar) ka weighted average.
- Jis item ki purchase likhi hi nahi, us ki bikri profit mein shamil nahi hoti (andaza nahi lagate).
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import DecimalField, ExpressionWrapper, F, Sum

from ..models import (Product, SaleItem, SaleItemBatchUsage, VendorExpense, VendorPurchase,
                      VendorPurchaseReturn)
from . import vendor_counter
from . import vendor_statement as vs
from .vendor_returns import returned_totals

ZERO = Decimal('0.00')
_MONEY = DecimalField(max_digits=18, decimal_places=4)


def _money(expr):
    return Sum(ExpressionWrapper(expr, output_field=_MONEY))


def build_profit(profile, start, end):
    vendor = profile.vendor
    totals = vs._period_totals(vendor, start, end)
    vat = vs._q((totals['sales'] - totals['payable']) * vs.vat_percent() / Decimal('100'))
    share = vs._q(totals['payable'] - vat)

    items = SaleItem.objects.filter(product__vendor=vendor, sale__sale_date__gte=vs._day_start(start),
                                    sale__sale_date__lt=vs._day_start(end + timedelta(days=1)))
    sold = {r['product']: r for r in items.values('product').annotate(
        units=Sum('qty'), extra=_money(F('qty') * F('options_extra_share')))}
    returned = returned_totals(vendor, start, end)
    for pid in returned['products']:                  # pichli muddat ki bikri ki wapsi bhi dikhe
        sold.setdefault(pid, {'units': 0, 'extra': 0})
    batch_share = dict(SaleItemBatchUsage.objects.filter(sale_item__in=items).values_list('sale_item__product')
                       .annotate(t=_money(F('qty') * F('cost_price'))))
    bought = {r['product']: r for r in VendorPurchase.objects.filter(
        profile=profile, cancelled_at__isnull=True, purchase_date__lte=end, product__isnull=False)
        .values('product').annotate(units=Sum('qty'), cost=_money(F('qty') * F('unit_cost')))}
    # Supplier ko wapas kiya maal average mein shamil nahi.
    sent_back = {r['purchase__product']: r for r in VendorPurchaseReturn.objects.filter(
        profile=profile, return_date__lte=end, purchase__cancelled_at__isnull=True)
        .values('purchase__product').annotate(units=Sum('qty'), cost=_money(F('qty') * F('purchase__unit_cost')))}
    for pid, back_row in sent_back.items():
        if pid in bought:
            bought[pid]['units'] = Decimal(str(bought[pid]['units'])) - Decimal(str(back_row['units']))
            bought[pid]['cost'] = Decimal(str(bought[pid]['cost'])) - Decimal(str(back_row['cost']))
    names = dict(Product.objects.filter(pk__in=sold).values_list('pk', 'name'))

    rows, cogs, unknown_share = [], ZERO, ZERO
    for pid, data in sold.items():
        back = returned['products'].get(pid, {'units': ZERO, 'payable': ZERO})
        units = Decimal(str(data['units'] or 0)) - back['units']
        item_share = vs._q(Decimal(batch_share.get(pid) or 0) + Decimal(data['extra'] or 0) - back['payable'])
        purchase = bought.get(pid)
        row = {'name': names.get(pid, ''), 'units': units.quantize(Decimal('0.001')).normalize(),
               'share': item_share, 'avg_cost': None, 'cost': None, 'profit': None}
        if purchase and purchase['units']:
            average = Decimal(purchase['cost']) / Decimal(purchase['units'])
            row['avg_cost'] = vs._q(average)
            row['cost'] = vs._q(average * units)
            row['profit'] = item_share - row['cost']
            cogs += row['cost']
        else:
            unknown_share += item_share
        rows.append(row)
    averages = {pid: Decimal(b['cost']) / Decimal(b['units']) for pid, b in bought.items() if b['units']}
    c_sales, c_cogs, c_unknown = vendor_counter.profit(
        vendor, vs._day_start(start), vs._day_start(end + timedelta(days=1)), averages)
    c_profit = c_sales - c_unknown - c_cogs
    rows.sort(key=lambda r: (r['profit'] is None, r['profit'] if r['profit'] is not None else ZERO, r['name']))

    expenses = vs._q(VendorExpense.objects.filter(
        profile=profile, cancelled_at__isnull=True, expense_date__gte=start, expense_date__lte=end)
        .aggregate(t=Sum('amount'))['t'])
    return {
        'start': start, 'end': end, 'rows': rows, 'share': share, 'deals': totals['deals'], 'vat': vat,
        'unknown_share': unknown_share, 'cogs': cogs, 'expenses': expenses, 'returns': returned['sales'],
        'profit': share - unknown_share - cogs - expenses + c_profit,
        'counter_sales': c_sales, 'counter_cogs': c_cogs, 'counter_unknown': c_unknown, 'counter_profit': c_profit,
        'incomplete': any(r['cost'] is None for r in rows),
    }
