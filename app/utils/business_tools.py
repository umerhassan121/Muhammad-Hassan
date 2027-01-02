"""Assistant ke read-only tools: sale, customer udhaar, low stock. Har tool ki apni ijazat (permission) hai."""
from decimal import Decimal

from django.db.models import F, Sum

from app.security.permissions import get_permission_mode, has_matrix_perm
from app.utils import income_assistant as ia

LIMIT = 20


def sales_summary(args, today):
    from app.models import Sale, SaleItem
    start, end = ia.resolve_period(args.get('period') or 'today', today, args.get('start_date'), args.get('end_date'))
    sales = Sale.objects.filter(sale_date__date__gte=start, sale_date__date__lte=end)
    gross = SaleItem.objects.filter(sale__in=sales).aggregate(t=Sum('total_amt'))['t'] or Decimal('0')
    discount = sales.aggregate(t=Sum('discount_value'))['t'] or Decimal('0')
    return {'from': start.isoformat(), 'to': end.isoformat(), 'bills': sales.count(),
            'sale_after_discount': float(gross - discount), 'note': 'Returns are not subtracted.'}


def customer_dues(args, today):
    from app.models import Customer
    from app.utils.bulk_totals import customer_balances
    due = {pk: bal for pk, bal in customer_balances().items() if bal > 0}
    names = Customer.objects.filter(pk__in=list(due))
    text = str(args.get('customer_name') or '').strip()
    if text:
        names = names.filter(name__icontains=text)
    rows = sorted(((n, due[pk]) for pk, n in names.values_list('pk', 'name')), key=lambda r: -r[1])
    return {'customers_with_dues': len(rows), 'total_due': float(sum((r[1] for r in rows), Decimal('0'))),
            'largest': [{'name': n, 'due': float(d)} for n, d in rows[:LIMIT]]}


def low_stock(args, today):
    from app.models import Inventory
    rows = (Inventory.objects.filter(stock__lt=F('product__low_stock_threshold'))
            .select_related('product', 'warehouse').order_by('stock', 'product__name'))
    return {'low_items': rows.count(),
            'items': [{'product': r.product.name, 'warehouse': r.warehouse.name, 'stock': r.stock,
                       'minimum': r.product.low_stock_threshold} for r in rows[:LIMIT]]}


TOOLS = {'sales_summary': (sales_summary, 'view_sales'),
         'customer_dues': (customer_dues, 'view_customers'),
         'low_stock': (low_stock, 'view_inventory')}


def run(name, args, today, user):
    func, key = TOOLS[name]
    if get_permission_mode() == 'enforce' and not has_matrix_perm(user, key):
        raise ValueError('Is user ko ye maloomat dekhne ki ijazat nahi.')
    return func(args if isinstance(args, dict) else {}, today)
