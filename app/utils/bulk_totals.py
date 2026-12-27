"""Reports ke jor ek hi baar mein (har customer / vendor / stock row ke liye alag query ke baghair).

Har function wahi hisaab karta hai jo model ka apna method ek row ke liye karta hai; tests dono ko milate hain.
"""
from decimal import Decimal

from django.db.models import DecimalField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce

ZERO = Decimal('0.0')


def inventory_value():
    """Sab Inventory rows ke Inventory.stock_value() ka jor."""
    from app.models import Inventory, StockBatch
    batches = {}
    for product_id, warehouse_id, qty, price in StockBatch.objects.values_list(
            'product_id', 'warehouse_id', 'remaining_qty', 'price').iterator():
        key = (product_id, warehouse_id)
        batches[key] = batches.get(key, 0) + Decimal(qty) * price
    return sum((batches.get(key, 0) for key in Inventory.objects.values_list('product_id', 'warehouse_id')),
               Decimal('0'))


def customer_balances():
    """{customer_id: Customer.adjusted_outstanding_balance()}"""
    from app.models import Customer, Sale, SaleRetrn
    from app.models import SaleItem
    due = dict(SaleItem.objects.order_by().values('sale__customer_id').annotate(t=Sum('total_amt'))
               .values_list('sale__customer_id', 't'))
    for row in Sale.objects.order_by().values('customer_id').annotate(d=Sum('discount_value'), p=Sum('paid')):
        due[row['customer_id']] = (due.get(row['customer_id']) or ZERO) - (row['d'] or ZERO) - (row['p'] or ZERO)
    back = dict(SaleRetrn.objects.order_by().values('sale__customer_id').annotate(
        t=Sum('return_items__total_amt')).values_list('sale__customer_id', 't'))
    return {pk: (due.get(pk) or ZERO) - (back.get(pk) or ZERO)
            for pk in Customer.objects.values_list('pk', flat=True)}


def vendor_balances():
    """{vendor_id: Vendor.outstanding_balance()}"""
    from app.models import Purchase, PurchaseRetrn, Vendor
    from app.models import PurchaseItem
    bought = dict(PurchaseItem.objects.order_by().values('purchase__vendor_id').annotate(t=Sum('total_amt'))
                  .values_list('purchase__vendor_id', 't'))
    paid = dict(Purchase.objects.order_by().values('vendor_id').annotate(t=Sum('paid')).values_list('vendor_id', 't'))
    back = dict(PurchaseRetrn.objects.order_by().values('vendor_id').annotate(
        t=Sum('return_items__total_amt')).values_list('vendor_id', 't'))
    out = {}
    for pk, opening in Vendor.objects.values_list('pk', 'opening_balance'):
        out[pk] = opening + (bought.get(pk) or ZERO) - (paid.get(pk) or ZERO) - (back.get(pk) or ZERO)
    return out


def child_sum(model, link, field, **filters):
    """annotate() ke liye: is row se jure `model` rows ke `field` ka jor, alag subquery mein.

    Ek hi annotate mein Sum('saleitem__total_amt') ke saath Sum('paid') likhne se bill ki paid /
    discount har item ki row par dobara jama hoti hai. Subquery se har jor alag banta hai.
    """
    money = DecimalField(max_digits=20, decimal_places=2)
    rows = (model.objects.filter(**{link: OuterRef('pk')}, **filters).order_by()
            .values(link).annotate(t=Sum(field)).values('t'))
    return Coalesce(Subquery(rows, output_field=money), Value(Decimal('0.00'), output_field=money), output_field=money)


def bill_sums(queryset, *fields):
    """Bill (Sale / Purchase) queryset ke apne columns ka jor, items ki join ke baghair: {field: total}."""
    model = queryset.model
    ids = queryset.order_by().values('pk')
    out = model.objects.filter(pk__in=ids).aggregate(**{f: Sum(f) for f in fields})
    return {f: out[f] or Decimal('0.00') for f in fields}
