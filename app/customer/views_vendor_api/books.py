"""books - vendor app ke liye purchase, kharch aur profit (sirf owner).

Logic web wali `vendor_books` / `vendor_profit` hi hai. Ye naam `roles.py` ki list mein NAHI hain,
is liye staff ko apne aap 403 milta hai.
"""
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Sum
from django.http import FileResponse, HttpResponse, JsonResponse
from django.utils import timezone

from ..views_vendor_portal import _stock_warehouse
from ...models import Inventory, Product, VendorExpense, VendorPurchase, VendorPurchaseBillPhoto, VendorSupplier
from .. import vendor_bill, vendor_books as books
from ..vendor_profit import build_profit
from ..views_vendor_books import _period
from ..views_rider_onboarding import _clean_doc_file

from .core import _data, _err, vendor_api
from .orders import _parse_page

BOOKS_PAGE_SIZE = 30


def _num(v):
    return None if v is None else float(v)


def _page(qs, request):
    number = _parse_page(request.GET.get('page'))
    pager = Paginator(qs, BOOKS_PAGE_SIZE)
    rows = list(pager.page(number)) if number <= pager.num_pages else []
    return rows, number, number < pager.num_pages


def _purchase_json(r):
    return {'id': r.pk, 'product_id': r.product_id, 'product': r.product_name, 'supplier': r.supplier,
            'qty': float(r.qty), 'unit_cost': float(r.unit_cost), 'total': float(r.total),
            'returned_qty': float(r.returned_qty), 'returned_total': float(r.returned_total),
            'date': r.purchase_date.isoformat(), 'note': r.note, 'cancelled': r.cancelled_at is not None, 'bill_key': r.bill_key, 'bill_no': r.bill_no}


def _expense_json(r):
    return {'id': r.pk, 'category': r.category, 'category_label': r.get_category_display(),
            'amount': float(r.amount), 'date': r.expense_date.isoformat(), 'note': r.note,
            'cancelled': r.cancelled_at is not None}


@vendor_api(['GET', 'POST'])
def api_purchases(request, profile):
    """GET ?page=  |  POST {product, supplier, qty, unit_cost, purchase_date?, note?, request_key}
    `request_key` app har naye form par banaye; dobara bhejne par doosri entry nahi banti."""
    if request.method == 'POST':
        d = _data(request)
        try:
            row = books.add_purchase(profile, profile.user, d.get('product'), str(d.get('supplier') or ''),
                                     d.get('qty'), d.get('unit_cost'), d.get('purchase_date'),
                                     str(d.get('note') or ''), str(d.get('request_key') or ''),
                                     str(d.get('bill_key') or ''), str(d.get('bill_no') or ''),
                                     sale_price=d.get('sale_price'))
        except books.BooksError as exc:
            return _err(str(exc))
        return JsonResponse({'ok': True, 'purchase': _purchase_json(row)})
    qs = VendorPurchase.objects.filter(profile=profile).prefetch_related('returns')
    rows, page, has_more = _page(qs, request)
    products = Product.objects.filter(vendor=profile.vendor, approval_status='approved').order_by('name')
    stock = dict(Inventory.objects.filter(warehouse=_stock_warehouse(), product__in=products)
                 .values_list('product_id', 'stock'))
    # har product ka aakhri cost rate (purani se nayi, aakhri wala reh jata hai)
    last_cost = dict(VendorPurchase.objects.filter(profile=profile, cancelled_at__isnull=True, product__isnull=False)
                     .order_by('purchase_date', 'id').values_list('product_id', 'unit_cost'))
    return JsonResponse({
        'ok': True, 'purchases': [_purchase_json(r) for r in rows],
        'supplier_dues': [{'supplier': n, 'due': float(v)} for n, v in books.supplier_dues(profile)],
        'bills': {k: {'total': float(x['total']), 'paid': float(x['paid']), 'last_payment_id': x['last_payment_id']}
                  for k, x in books.bill_totals(profile, [r.bill_key for r in rows]).items()}, 'page': page, 'has_more': has_more,
        'products': [{'id': i, 'name': n, 'barcode': c or '', 'serial_no': sn or '', 'price': float(op or pr or 0), 'stock': float(stock.get(i) or 0),
                      'last_cost': float(last_cost.get(i) or 0)}
                     for i, n, c, sn, op, pr in products.values_list('pk', 'name', 'barcode', 'serial_no', 'original_price', 'price')],
        'suppliers': sorted(set(qs.values_list('supplier', flat=True))
                            | set(VendorSupplier.objects.filter(profile=profile).values_list('name', flat=True))),
        'supplier_info': list(VendorSupplier.objects.filter(profile=profile).values('name', 'phone', 'address')),
    })


@vendor_api(['POST'])
def api_purchase_cancel(request, profile, pk):
    try:
        row = books.cancel_purchase(profile, pk)
    except books.BooksError as exc:
        return _err(str(exc))
    return JsonResponse({'ok': True, 'purchase': _purchase_json(row)})


@vendor_api(['POST'])
def api_purchase_return(request, profile, pk):
    """POST {qty, request_key}"""
    d = _data(request)
    try:
        books.return_purchase(profile, profile.user, pk, d.get('qty'), str(d.get('request_key') or ''))
    except books.BooksError as exc:
        return _err(str(exc))
    return JsonResponse({'ok': True})


@vendor_api(['POST'])
def api_purchase_pay(request, profile):
    """POST {bill_key, amount, request_key}"""
    d = _data(request)
    try:
        books.add_payment(profile, profile.user, str(d.get('bill_key') or ''), d.get('amount'),
                          str(d.get('request_key') or ''))
    except books.BooksError as exc:
        return _err(str(exc))
    return JsonResponse({'ok': True})


@vendor_api(['POST'])
def api_purchase_pay_cancel(request, profile, pk):
    try:
        books.cancel_payment(profile, pk)
    except books.BooksError as exc:
        return _err(str(exc))
    return JsonResponse({'ok': True})


@vendor_api(['POST'])
def api_supplier_save(request, profile):
    """POST {name, phone?, address?}"""
    d = _data(request)
    try:
        books.save_supplier(profile, str(d.get('name') or ''), str(d.get('phone') or ''), str(d.get('address') or ''))
    except books.BooksError as exc:
        return _err(str(exc))
    return JsonResponse({'ok': True})


@vendor_api(['GET'])
def api_purchase_bill(request, profile):
    """GET ?bill_key="""
    bill = vendor_bill.get_bill(profile, request.GET.get('bill_key'))
    if bill is None:
        return _err('Ye bill nahi mila.')
    return JsonResponse({'ok': True, 'bill': bill})


@vendor_api(['GET'])
def api_purchase_bill_pdf(request, profile):
    """GET ?bill_key= -> PDF file (app se share)."""
    bill = vendor_bill.get_bill(profile, request.GET.get('bill_key'))
    if bill is None:
        return _err('Ye bill nahi mila.')
    resp = HttpResponse(vendor_bill.render_bill_pdf(bill), content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="purchase-{bill["date"]}.pdf"'
    return resp


@vendor_api(['GET', 'POST'])
def api_purchase_bill_photo(request, profile):
    """GET ?bill_key= -> photo  |  POST multipart {bill_key, image}"""
    source = request.POST if request.method == 'POST' else request.GET
    bill_key = str(source.get('bill_key') or '').strip()
    if vendor_bill.get_bill(profile, bill_key) is None:
        return _err('Ye bill nahi mila.')
    row = VendorPurchaseBillPhoto.objects.filter(profile=profile, bill_key=bill_key).first()
    if request.method == 'GET':
        if row is None or not row.image.storage.exists(row.image.name):
            return _err('Is bill ki photo nahi hai.', 404)
        return FileResponse(row.image.open('rb'), content_type='image/jpeg')
    try:
        f = _clean_doc_file(request.FILES.get('image'))
    except ValueError as exc:
        return _err(str(exc))
    head = f.read(5)
    f.seek(0)
    if head == b'%PDF-':
        return _err('Sirf photo lagayein.')
    with transaction.atomic():
        row, _ = VendorPurchaseBillPhoto.objects.select_for_update().get_or_create(profile=profile, bill_key=bill_key)
        old = row.image.name
        row.image = f
        row.save()
        if old:
            storage = row.image.storage
            transaction.on_commit(lambda: storage.delete(old))
    return JsonResponse({'ok': True})


@vendor_api(['GET', 'POST'])
def api_expenses(request, profile):
    """GET ?page=  |  POST {category, amount, expense_date?, note?, request_key}"""
    if request.method == 'POST':
        d = _data(request)
        try:
            row = books.add_expense(profile, profile.user, str(d.get('category') or ''), d.get('amount'),
                                    d.get('expense_date'), str(d.get('note') or ''), str(d.get('request_key') or ''))
        except books.BooksError as exc:
            return _err(str(exc))
        return JsonResponse({'ok': True, 'expense': _expense_json(row)})
    qs = VendorExpense.objects.filter(profile=profile)
    rows, page, has_more = _page(qs, request)
    today = timezone.localdate()
    month = qs.filter(cancelled_at__isnull=True, expense_date__gte=today.replace(day=1),
                      expense_date__lte=today).aggregate(t=Sum('amount'))['t']
    return JsonResponse({
        'ok': True, 'expenses': [_expense_json(r) for r in rows], 'page': page, 'has_more': has_more,
        'month_total': float(month or 0),
        'categories': [{'code': c, 'label': l} for c, l in VendorExpense.CATEGORY_CHOICES],
    })


@vendor_api(['POST'])
def api_expense_cancel(request, profile, pk):
    try:
        row = books.cancel_expense(profile, pk)
    except books.BooksError as exc:
        return _err(str(exc))
    return JsonResponse({'ok': True, 'expense': _expense_json(row)})


@vendor_api(['GET'])
def api_profit(request, profile):
    """GET ?from=YYYY-MM-DD&to=YYYY-MM-DD (default: is mahina)."""
    period = _period(request)
    if period is None:
        return _err('Tareekh sahi nahi (zyada se zyada 1 saal, aaj tak).')
    r = build_profit(profile, *period)
    out = {k: _num(r[k]) for k in ('share', 'deals', 'vat', 'unknown_share', 'cogs', 'expenses', 'returns', 'profit',
                                    'counter_sales', 'counter_cogs', 'counter_unknown', 'counter_profit')}
    out.update({
        'ok': True, 'from': r['start'].isoformat(), 'to': r['end'].isoformat(), 'incomplete': r['incomplete'],
        'rows': [{'name': x['name'], 'units': float(x['units']), 'share': _num(x['share']),
                  'avg_cost': _num(x['avg_cost']), 'cost': _num(x['cost']), 'profit': _num(x['profit'])}
                 for x in r['rows']],
    })
    return JsonResponse(out)
