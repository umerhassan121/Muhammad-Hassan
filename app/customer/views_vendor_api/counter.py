"""Counter sale API (vendor app). Commission nahi."""
from django.db.models import Q, Sum
from django.http import JsonResponse

from ...models import Inventory, Product, VendorCounterCustomer, VendorCounterSale, VendorCounterSaleItem
from .. import vendor_counter as vc
from ..views_vendor_portal import _stock_warehouse
from .core import _data, _err, vendor_api

PAGE = 30


def _fail(e):
    return _err(str(e), 404 if e.code == 'not_found' else 400, code=e.code)


def _sale_json(s):
    return {
        'id': s.pk, 'sale_no': s.sale_no, 'created_at': s.created_at.isoformat(),
        'payment_method': s.payment_method, 'discount': float(s.discount), 'total': float(s.total),
        'paid': float(s.paid), 'cancelled': s.cancelled_at is not None,
        'customer': {'id': s.customer_id, 'name': s.customer.name} if s.customer_id else None,
        'items': [{'product_id': i.product_id, 'name': i.name, 'qty': i.qty, 'price': float(i.price),
                   'total': float(i.total)} for i in s.items.all()],
    }


def _customer_json(c):
    return {'id': c.pk, 'name': c.name, 'phone': c.phone, 'balance': float(vc.balance(c))}


@vendor_api(['GET'])
def api_counter_products(request, profile):
    """POS ke liye saare approved products ek hi dafa; `sold` = counter par kitna bika (top items)."""
    warehouse = _stock_warehouse()
    products = Product.objects.filter(vendor=profile.vendor, approval_status='approved')
    stock = {}
    for pid, qty, held in (Inventory.objects.filter(warehouse=warehouse, product__in=products)
                           .values_list('product_id', 'stock', 'reserved_stock')):
        stock[pid] = max(float(qty or 0) - float(held or 0), 0)
    sold = dict(VendorCounterSaleItem.objects
                .filter(sale__vendor=profile.vendor, sale__cancelled_at__isnull=True)
                .values_list('product_id').annotate(t=Sum('qty')))
    return JsonResponse({'ok': True, 'products': [
        {'id': pk, 'name': name, 'barcode': code or '', 'serial_no': serial or '', 'price': float(price or 0),
         'stock': stock.get(pk, 0), 'sold': float(sold.get(pk) or 0)}
        for pk, name, code, serial, price in
        products.order_by('name').values_list('pk', 'name', 'barcode', 'serial_no', 'price')]})


@vendor_api(['GET', 'POST'])
def api_counter_sales(request, profile):
    if request.method == 'POST':
        try:
            sale, created = vc.create_sale(profile, request.vendor_staff, _data(request), _stock_warehouse())
        except vc.CounterError as e:
            return _fail(e)
        return JsonResponse({'ok': True, 'duplicate': not created, 'sale': _sale_json(sale)})
    raw = request.GET.get('page', '1')
    page = max(int(raw), 1) if raw.isdigit() and len(raw) < 7 else 1
    qs = (VendorCounterSale.objects.filter(vendor=profile.vendor)
          .select_related('customer').prefetch_related('items'))
    rows = list(qs[(page - 1) * PAGE: page * PAGE + 1])
    return JsonResponse({'ok': True, 'page': page, 'has_more': len(rows) > PAGE,
                         'sales': [_sale_json(s) for s in rows[:PAGE]]})


@vendor_api(['POST'])
def api_counter_sale_cancel(request, profile, pk):
    try:
        sale = vc.cancel_sale(profile.vendor, pk, _stock_warehouse())
    except vc.CounterError as e:
        return _fail(e)
    return JsonResponse({'ok': True, 'sale': _sale_json(sale)})


@vendor_api(['GET', 'POST'])
def api_counter_customers(request, profile):
    if request.method == 'POST':
        d = _data(request)
        name = str(d.get('name') or '').strip()[:100]
        if not name:
            return _err('Customer ka naam likhein.', code='bad_name')
        c = VendorCounterCustomer.objects.create(vendor=profile.vendor, name=name,
                                                 phone=str(d.get('phone') or '').strip()[:20])
        return JsonResponse({'ok': True, 'customer': _customer_json(c)})
    q = request.GET.get('q', '').strip()[:50]
    qs = VendorCounterCustomer.objects.filter(vendor=profile.vendor)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q))
    return JsonResponse({'ok': True, 'customers': [_customer_json(c) for c in qs[:100]]})


@vendor_api(['POST'])
def api_counter_customer_pay(request, profile, pk):
    try:
        c = vc.add_payment(profile.vendor, pk, _data(request))
    except vc.CounterError as e:
        return _fail(e)
    return JsonResponse({'ok': True, 'customer': _customer_json(c)})
