"""Returns screen ki API: sale return aur purchase return."""
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse

from ...models import VendorCounterReturn, VendorCounterSale, VendorPurchase, VendorPurchaseReturn
from .. import counter_returns as cr
from .. import vendor_books as books
from .. import vendor_counter as vc
from ..views_vendor_portal import _stock_warehouse
from .core import _data, _err, vendor_api

LIMIT = 30


def _note(r):
    return {'no': f'SR-{r.return_no}', 'date': r.created_at.isoformat(), 'ref': f'Sale #{r.sale.sale_no}',
            'reason': r.reason, 'total': float(r.total), 'credit': float(r.credit), 'method': r.method,
            'lines': [{'name': i['name'], 'qty': i['qty'], 'amount': float(i['amount'])} for i in r.items]}


@vendor_api(['GET', 'POST'])
def api_sale_returns(request, profile):
    if request.method == 'POST':
        try:
            row, _ = cr.create_return(profile, _data(request), _stock_warehouse())
        except vc.CounterError as e:
            return _err(str(e), code=e.code)
        return JsonResponse({'ok': True, 'note': _note(row)})
    q = request.GET.get('q', '').strip().lstrip('#')[:50]
    qs = VendorCounterSale.objects.filter(vendor=profile.vendor, cancelled_at__isnull=True)
    if q:
        match = Q(items__name__icontains=q) | Q(customer__name__icontains=q) | Q(items__product__barcode=q)
        if q.isdigit() and len(q) < 10:
            match |= Q(sale_no=int(q))
        qs = qs.filter(pk__in=qs.filter(match).values('pk'))
    bills = []
    for s in qs.select_related('customer').prefetch_related('items', 'returns').order_by('-id')[:LIMIT]:
        done = cr.returned_qty(s)
        gross = sum((i.total for i in s.items.all()), vc.ZERO)
        factor = float(s.total / gross) if gross else 0
        bills.append({
            'id': str(s.pk), 'title': f'Sale #{s.sale_no}', 'date': s.created_at.isoformat(),
            'party': s.customer.name if s.customer else 'Walk-in', 'udhaar': s.payment_method == 'udhaar',
            'lines': [{'id': i.pk, 'name': i.name, 'qty': i.qty, 'left': round(i.qty - done.get(i.pk, 0), 3),
                       'rate': round(float(i.price) * factor, 4)} for i in s.items.all()]})
    history = VendorCounterReturn.objects.filter(vendor=profile.vendor).select_related('sale')[:LIMIT]
    return JsonResponse({'ok': True, 'bills': bills, 'history': [_note(r) for r in history]})


def _purchase_note(rows):
    first = rows[0]
    lines = [{'name': r.purchase.product_name, 'qty': float(r.qty),
              'amount': round(float(r.qty * r.purchase.unit_cost), 2)} for r in rows]
    return {'no': f'PR-{first.pk}', 'date': first.created_at.isoformat(), 'ref': first.purchase.supplier,
            'reason': first.reason, 'total': round(sum(x['amount'] for x in lines), 2), 'credit': 0,
            'method': '', 'lines': lines}


@vendor_api(['GET', 'POST'])
def api_purchase_returns(request, profile):
    if request.method == 'POST':
        d = _data(request)
        key = str(d.get('request_key') or '')[:40]
        reason = str(d.get('reason') or '').strip()[:100]
        items = d.get('items')
        if not key or not reason or not isinstance(items, list) or not 1 <= len(items) <= 100:
            return _err('Select items and a return reason.')
        try:
            with transaction.atomic():          # ek item fail ho to kuch bhi wapas na ho
                rows = []
                for x in items:
                    pk = str(x.get('item_id')) if isinstance(x, dict) else ''
                    if not pk.isdigit():
                        raise books.BooksError('Return items are not valid.')
                    row = books.return_purchase(profile, profile.user, int(pk), x.get('qty'), f'{key}:{pk}')
                    VendorPurchaseReturn.objects.filter(pk=row.pk).update(reason=reason)
                    row.reason = reason
                    rows.append(row)
        except books.BooksError as exc:
            return _err(str(exc))
        return JsonResponse({'ok': True, 'note': _purchase_note(rows)})
    q = request.GET.get('q', '').strip()[:50]
    qs = VendorPurchase.objects.filter(profile=profile, cancelled_at__isnull=True)
    if q:
        qs = qs.filter(Q(supplier__icontains=q) | Q(bill_no__icontains=q) | Q(product_name__icontains=q)
                       | Q(product__barcode=q))
    keys = []                                   # naye bill pehle; bill ke saare items saath
    for pk, bill in qs.order_by('-id').values_list('pk', 'bill_key')[:300]:
        key = bill or f'p{pk}'
        if key not in keys:
            keys.append(key)
    keys = keys[:LIMIT]
    singles = [int(k[1:]) for k in keys if k[:1] == 'p' and k[1:].isdigit()]
    rows = (VendorPurchase.objects.filter(profile=profile, cancelled_at__isnull=True)
            .filter(Q(bill_key__in=[k for k in keys]) | Q(pk__in=singles))
            .prefetch_related('returns').order_by('id'))
    grouped = {}
    for r in rows:
        grouped.setdefault(r.bill_key or f'p{r.pk}', []).append(r)
    bills = []
    for key in keys:
        group = grouped.get(key)
        if not group:
            continue
        first = group[0]
        bills.append({
            'id': key, 'title': first.supplier + (f' - Bill {first.bill_no}' if first.bill_no else ''),
            'date': first.purchase_date.isoformat(), 'party': first.supplier, 'udhaar': False,
            'lines': [{'id': r.pk, 'name': r.product_name, 'qty': float(r.qty),
                       'left': float(r.qty - r.returned_qty) if r.product_id else 0,
                       'rate': float(r.unit_cost)} for r in group]})
    history = {}
    for r in (VendorPurchaseReturn.objects.filter(profile=profile).select_related('purchase')
              .order_by('-id')[:100]):
        batch = r.request_key.rsplit(':', 1)[0] if ':' in r.request_key else f'r{r.pk}'
        history.setdefault(batch, []).insert(0, r)
    return JsonResponse({'ok': True, 'bills': bills,
                         'history': [_purchase_note(x) for x in list(history.values())[:LIMIT]]})
