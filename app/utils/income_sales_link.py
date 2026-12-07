"""Income Sources: automatic daily figures from Sales / POS.

Same numbers as Profit Analysis:
  income  = sum(SaleItem.total_amt - SaleItem.discount)          (net of the bill discount share)
  expense = sum(SaleItem.cost_amount)  (FIFO cost of goods sold; old lines without a saved cost:
            total_amt - profit)
Returns are netted on the day they are made:
  sale return      -> income  - return amount; with the 'cogs' basis the expense is also reduced by the cost
                      the goods go back to stock at (original unit cost, same as the stock batch).
  purchase return  -> only with the 'purchase' basis: expense - return amount.
Optional expense basis 'purchase': income stays the same, but expense = sum(PurchaseItem.total_amt)
of the purchases made that day (same warehouse / category filter) minus the purchase returns.
"""
from decimal import Decimal

from django.db.models import Q

from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import Cast
from django.db.models.functions import Coalesce, TruncDate

ZERO = Decimal('0')
_MONEY = DecimalField(max_digits=15, decimal_places=2)


def purchases_daily(start, end, warehouse_id=None, category_ids=None):
    """{date: purchase total} for start..end (inclusive), optionally one warehouse and / or only products of
    the given categories."""
    from app.models import PurchaseItem

    qs = PurchaseItem.objects.filter(purchase__pur_date__date__gte=start, purchase__pur_date__date__lte=end)
    if warehouse_id:
        qs = qs.filter(purchase__warehouse_id=warehouse_id)
    if category_ids is not None:
        qs = qs.filter(product__category_id__in=list(category_ids))
    rows = (qs.annotate(d=TruncDate('purchase__pur_date')).values('d')
            .annotate(tot=Sum('total_amt')).order_by('d'))
    return {r['d']: (r['tot'] or ZERO) for r in rows if r['d'] is not None}


def sale_returns_daily(start, end, warehouse_id=None, category_ids=None):
    """{date: (return amount, cost that went back to stock)} for start..end (inclusive)."""
    from app.models import SaleItem, SaleRetrnItem
    from app.utils.income_tree import return_unit_cost

    qs = SaleRetrnItem.objects.filter(sale_return__sale_return_date__date__gte=start,
                                      sale_return__sale_return_date__date__lte=end)
    if warehouse_id:
        qs = qs.filter(Q(sale_return__sale__warehouse_id=warehouse_id) |
                       Q(sale_return__sale__isnull=True, sale_return__warehouse_id=warehouse_id))
    if category_ids is not None:
        qs = qs.filter(product__category_id__in=list(category_ids))
    items = list(qs.annotate(d=TruncDate('sale_return__sale_return_date'))
                 .values_list('d', 'sale_return__sale_id', 'product_id', 'qty', 'price', 'total_amt'))
    if not items:
        return {}
    sale_ids = {i[1] for i in items if i[1]}
    costs = {}
    if sale_ids:
        for sid, pid, c, q in (SaleItem.objects.filter(sale_id__in=sale_ids, product_id__in={i[2] for i in items})
                               .order_by().values_list('sale_id', 'product_id')
                               .annotate(c=Sum('cost_amount'), q=Sum('qty'))):
            costs[(sid, pid)] = (c, q)
    out = {}
    for when, sid, pid, qty, price, total in items:
        c, q = costs.get((sid, pid), (None, None))
        cost = Decimal(str(qty)) * return_unit_cost(c, q, price)
        inc, exp = out.get(when, (ZERO, ZERO))
        out[when] = (inc + (total or ZERO), exp + cost)
    return out


def purchase_returns_daily(start, end, warehouse_id=None, category_ids=None):
    """{date: purchase return total} for start..end (inclusive)."""
    from app.models import PurchaseRetrnItem

    qs = PurchaseRetrnItem.objects.filter(purchase_return__purchase_return_date__date__gte=start,
                                          purchase_return__purchase_return_date__date__lte=end)
    if warehouse_id:
        qs = qs.filter(Q(purchase_return__purchase__warehouse_id=warehouse_id) |
                       Q(purchase_return__purchase__isnull=True, purchase_return__warehouse_id=warehouse_id))
    if category_ids is not None:
        qs = qs.filter(product__category_id__in=list(category_ids))
    rows = (qs.annotate(d=TruncDate('purchase_return__purchase_return_date')).values('d')
            .annotate(tot=Sum('total_amt')).order_by('d'))
    return {r['d']: (r['tot'] or ZERO) for r in rows if r['d'] is not None}


def sales_daily(start, end, warehouse_id=None, expense_basis='cogs', category_ids=None):
    """{date: (income, expense)} for start..end (inclusive), optionally one warehouse only, or only the
    products of the given categories (category_ids). expense_basis 'cogs' = cost of goods sold,
    'purchase' = purchases of the day. Sale / purchase returns are netted (see the module doc)."""
    sold = _sales_cogs_daily(start, end, warehouse_id, category_ids)
    sale_ret = sale_returns_daily(start, end, warehouse_id, category_ids)
    merged = {}
    if expense_basis == 'purchase':
        bought = purchases_daily(start, end, warehouse_id, category_ids)
        pur_ret = purchase_returns_daily(start, end, warehouse_id, category_ids)
        for d in set(sold) | set(bought) | set(sale_ret) | set(pur_ret):
            inc = sold.get(d, (ZERO, ZERO))[0] - sale_ret.get(d, (ZERO, ZERO))[0]
            exp = bought.get(d, ZERO) - pur_ret.get(d, ZERO)
            merged[d] = (inc, exp)
        return merged
    for d in set(sold) | set(sale_ret):
        s_inc, s_exp = sold.get(d, (ZERO, ZERO))
        r_inc, r_cost = sale_ret.get(d, (ZERO, ZERO))
        merged[d] = (s_inc - r_inc, s_exp - r_cost)
    return merged


def _sales_cogs_daily(start, end, warehouse_id=None, category_ids=None):
    from app.models import SaleItem

    qs = SaleItem.objects.filter(sale__sale_date__date__gte=start, sale__sale_date__date__lte=end)
    if warehouse_id:
        qs = qs.filter(sale__warehouse_id=warehouse_id)
    if category_ids is not None:
        qs = qs.filter(product__category_id__in=list(category_ids))
    revenue = ExpressionWrapper(F('total_amt') - F('discount'), output_field=_MONEY)
    cost = Coalesce(F('cost_amount'), ExpressionWrapper(F('total_amt') - F('profit'), output_field=_MONEY),
                    output_field=_MONEY)
    rows = (qs.annotate(d=TruncDate('sale__sale_date')).values('d')
            .annotate(inc=Sum(revenue), exp=Sum(cost)).order_by('d'))
    return {r['d']: (r['inc'] or ZERO, r['exp'] or ZERO) for r in rows if r['d'] is not None}


def unsold_stock_value(warehouse_id=None, category_ids=None):
    """Value of the stock still on the shelf RIGHT NOW (sum of remaining_qty x purchase price of the
    stock batches), optionally one warehouse only. Information only: it is never added to income,
    expense or profit, so nothing is counted twice."""
    from app.models import StockBatch

    qs = StockBatch.objects.filter(remaining_qty__gt=0)
    if warehouse_id:
        qs = qs.filter(warehouse_id=warehouse_id)
    if category_ids is not None:
        qs = qs.filter(product__category_id__in=list(category_ids))
    qty = Cast(F('remaining_qty'), DecimalField(max_digits=18, decimal_places=4))
    val = ExpressionWrapper(qty * F('price'), output_field=DecimalField(max_digits=20, decimal_places=4))
    total = qs.aggregate(v=Sum(val))['v'] or ZERO
    return Decimal(total).quantize(Decimal('0.01'))


def unsold_stock_sale_value(warehouse_id=None, category_ids=None):
    """Value of the stock still on the shelf at its SELLING price (remaining_qty x selling_price; a batch
    without a selling price counts at its purchase price). Information only, like unsold_stock_value."""
    from django.db.models import Case, When

    from app.models import StockBatch

    qs = StockBatch.objects.filter(remaining_qty__gt=0)
    if warehouse_id:
        qs = qs.filter(warehouse_id=warehouse_id)
    if category_ids is not None:
        qs = qs.filter(product__category_id__in=list(category_ids))
    qty = Cast(F('remaining_qty'), DecimalField(max_digits=18, decimal_places=4))
    unit = Case(When(selling_price__gt=0, then=F('selling_price')), default=F('price'),
                output_field=DecimalField(max_digits=12, decimal_places=2))
    val = ExpressionWrapper(qty * unit, output_field=DecimalField(max_digits=20, decimal_places=4))
    total = qs.aggregate(v=Sum(val))['v'] or ZERO
    return Decimal(total).quantize(Decimal('0.01'))


def no_selling_price_batches(warehouse_id=None, category_ids=None):
    """How many batches still on the shelf (remaining_qty > 0) have NO selling price (selling_price = 0).
    Same warehouse / category filters as unsold_stock_value. Information only: those batches are counted
    at their purchase price in unsold_stock_sale_value, so the Lagat vs Sale gap is understated."""
    from app.models import StockBatch

    qs = StockBatch.objects.filter(remaining_qty__gt=0, selling_price=0)
    if warehouse_id:
        qs = qs.filter(warehouse_id=warehouse_id)
    if category_ids is not None:
        qs = qs.filter(product__category_id__in=list(category_ids))
    return qs.count()


def customer_baqi_map(warehouse_id=None, category_ids=None):
    """{customer_id: baqi (udhaar) right now} from the sales of one warehouse (or all sales):
    sale totals - discount - paid - sale returns. Same rule as Customer.adjusted_outstanding_balance, but
    each figure is summed on its own so discount / paid are not multiplied by the number of items."""
    from app.models import Sale, SaleItem, SaleRetrnItem

    if category_ids is not None:
        return _baqi_by_category(list(category_ids))
    items, sales, rets = SaleItem.objects.all(), Sale.objects.all(), SaleRetrnItem.objects.all()
    if warehouse_id:
        items = items.filter(sale__warehouse_id=warehouse_id)
        sales = sales.filter(warehouse_id=warehouse_id)
        rets = rets.filter(sale_return__sale__warehouse_id=warehouse_id)
    out = {}
    for cid, tot in items.order_by().values_list('sale__customer_id').annotate(t=Sum('total_amt')):
        out[cid] = out.get(cid, ZERO) + (tot or ZERO)
    for cid, disc, paid in sales.order_by().values_list('customer_id').annotate(d=Sum('discount_value'), p=Sum('paid')):
        out[cid] = out.get(cid, ZERO) - (disc or ZERO) - (paid or ZERO)
    for cid, tot in rets.order_by().values_list('sale_return__customer_id').annotate(t=Sum('total_amt')):
        if cid is not None:
            out[cid] = out.get(cid, ZERO) - (tot or ZERO)
    return out


def _baqi_by_category(category_ids):
    """{customer_id: baqi} for the products of the given categories. A bill's udhaar is split between the
    categories by the share of each category in the bill's item total (discount and paid are spread the same
    way); returns of those products are subtracted."""
    from app.models import Sale, SaleItem, SaleRetrnItem

    if not category_ids:
        return {}
    sale_ids = Sale.objects.filter(saleitem__product__category_id__in=category_ids).values('id').distinct()
    all_items = dict(SaleItem.objects.filter(sale__in=sale_ids).order_by().values_list('sale_id')
                     .annotate(t=Sum('total_amt')))
    cat_items = dict(SaleItem.objects.filter(product__category_id__in=category_ids).order_by()
                     .values_list('sale_id').annotate(t=Sum('total_amt')))
    out = {}
    for sid, cid, disc, paid in Sale.objects.filter(id__in=sale_ids).values_list(
            'id', 'customer_id', 'discount_value', 'paid'):
        total = all_items.get(sid) or ZERO
        part = cat_items.get(sid) or ZERO
        if total <= 0 or part <= 0:
            continue
        share = part / total
        out[cid] = out.get(cid, ZERO) + share * (total - (disc or ZERO) - (paid or ZERO))
    for cid, tot in (SaleRetrnItem.objects.filter(product__category_id__in=category_ids).order_by()
                     .values_list('sale_return__customer_id').annotate(t=Sum('total_amt'))):
        if cid is not None:
            out[cid] = out.get(cid, ZERO) - (tot or ZERO)
    return {c: a.quantize(Decimal('0.01')) for c, a in out.items()}


def unassigned_income(start, end, mapped_category_ids):
    """Net sales (income) of the range from products whose category belongs to NO category-linked source
    (including products with no category) - so a missing link is visible."""
    from app.models import SaleItem

    qs = SaleItem.objects.filter(sale__sale_date__date__gte=start, sale__sale_date__date__lte=end)
    if mapped_category_ids:
        qs = qs.exclude(product__category_id__in=list(mapped_category_ids))
    revenue = ExpressionWrapper(F('total_amt') - F('discount'), output_field=_MONEY)
    total = qs.aggregate(v=Sum(revenue))['v'] or ZERO
    from app.models import SaleRetrnItem
    rq = SaleRetrnItem.objects.filter(sale_return__sale_return_date__date__gte=start,
                                      sale_return__sale_return_date__date__lte=end)
    if mapped_category_ids:
        rq = rq.exclude(product__category_id__in=list(mapped_category_ids))
    return total - (rq.aggregate(v=Sum('total_amt'))['v'] or ZERO)


def vendor_dena_map(warehouse_id=None, category_ids=None):
    """{vendor_id: dena (supplier udhaar) right now} from the purchases of one warehouse (or all purchases):
    purchase totals - paid - purchase returns. Each figure is summed on its own (paid is not multiplied by the
    number of items). The vendor's opening balance is not included."""
    from app.models import Purchase, PurchaseItem, PurchaseRetrnItem

    if category_ids is not None:
        return _dena_by_category(list(category_ids))
    items, purchases, rets = PurchaseItem.objects.all(), Purchase.objects.all(), PurchaseRetrnItem.objects.all()
    if warehouse_id:
        items = items.filter(purchase__warehouse_id=warehouse_id)
        purchases = purchases.filter(warehouse_id=warehouse_id)
        rets = rets.filter(purchase_return__purchase__warehouse_id=warehouse_id)
    out = {}
    for vid, tot in items.order_by().values_list('purchase__vendor_id').annotate(t=Sum('total_amt')):
        out[vid] = out.get(vid, ZERO) + (tot or ZERO)
    for vid, paid in purchases.order_by().values_list('vendor_id').annotate(p=Sum('paid')):
        out[vid] = out.get(vid, ZERO) - (paid or ZERO)
    for vid, tot in rets.order_by().values_list('purchase_return__vendor_id').annotate(t=Sum('total_amt')):
        if vid is not None:
            out[vid] = out.get(vid, ZERO) - (tot or ZERO)
    return out


def _dena_by_category(category_ids):
    """{vendor_id: dena} for the products of the given categories. A bill's unpaid part is split between the
    categories by the share of each category in the bill's item total; returns of those products are subtracted."""
    from app.models import Purchase, PurchaseItem, PurchaseRetrnItem

    if not category_ids:
        return {}
    pur_ids = Purchase.objects.filter(purchaseitem__product__category_id__in=category_ids).values('id').distinct()
    all_items = dict(PurchaseItem.objects.filter(purchase__in=pur_ids).order_by().values_list('purchase_id')
                     .annotate(t=Sum('total_amt')))
    cat_items = dict(PurchaseItem.objects.filter(product__category_id__in=category_ids).order_by()
                     .values_list('purchase_id').annotate(t=Sum('total_amt')))
    out = {}
    for pid, vid, paid in Purchase.objects.filter(id__in=pur_ids).values_list('id', 'vendor_id', 'paid'):
        total = all_items.get(pid) or ZERO
        part = cat_items.get(pid) or ZERO
        if total <= 0 or part <= 0:
            continue
        out[vid] = out.get(vid, ZERO) + (part / total) * (total - (paid or ZERO))
    for vid, tot in (PurchaseRetrnItem.objects.filter(product__category_id__in=category_ids).order_by()
                     .values_list('purchase_return__vendor_id').annotate(t=Sum('total_amt'))):
        if vid is not None:
            out[vid] = out.get(vid, ZERO) - (tot or ZERO)
    return {v: a.quantize(Decimal('0.01')) for v, a in out.items()}
