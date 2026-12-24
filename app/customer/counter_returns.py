"""Counter sale ki wapsi: stock wapas, raqam / udhaar ka hisaab."""
from django.db import transaction
from django.db.models import F

from ..models import Inventory, StockBatch, Vendor, VendorCounterReturn, VendorCounterSale
from . import vendor_counter as vc
from .vendor_stock import parse_qty


def returned_qty(sale):
    """{sale item id: ab tak wapas hui qty}."""
    out = {}
    for r in sale.returns.all():
        for i in r.items:
            out[i['item_id']] = out.get(i['item_id'], 0) + i['qty']
    return out


@transaction.atomic
def create_return(profile, data, warehouse):
    """Return (return, created)."""
    key = vc.parse_uuid(data.get('client_uuid'))
    vendor = Vendor.objects.select_for_update().get(pk=profile.vendor_id)
    old = VendorCounterReturn.objects.filter(vendor=vendor, client_uuid=key).first()
    if old:
        return old, False
    if not warehouse:
        raise vc.CounterError('Warehouse is not set up.', 'no_warehouse')
    sale_id = str(data.get('sale_id'))
    sale = (VendorCounterSale.objects.select_for_update().filter(pk=sale_id, vendor=vendor).first()
            if sale_id.isdigit() else None)
    if sale is None or sale.cancelled_at:
        raise vc.CounterError('Sale not found or already cancelled.', 'not_found')
    reason = str(data.get('reason') or '').strip()[:100]
    if not reason:
        raise vc.CounterError('Select a return reason.', 'no_reason')
    method = str(data.get('method') or 'cash')
    if method not in ('cash', 'online'):
        raise vc.CounterError('Refund must be cash or online.', 'bad_payment')

    items = {i.pk: i for i in sale.items.select_related('product')}
    done = returned_qty(sale)
    wanted = {}
    for x in data.get('items') if isinstance(data.get('items'), list) else []:
        raw = str(x.get('item_id')) if isinstance(x, dict) else ''
        qty = parse_qty(x.get('qty')) if raw.isdigit() else None
        if qty is None or int(raw) not in items or int(raw) in wanted:
            raise vc.CounterError('Return items are not valid.', 'bad_items')
        item = items[int(raw)]
        if float(qty) > item.qty - done.get(item.pk, 0) + 1e-9:
            raise vc.CounterError(f'{item.name}: return quantity is more than what is left.', 'bad_qty')
        wanted[item.pk] = float(qty)
    if not wanted:
        raise vc.CounterError('Select at least one item.', 'bad_items')

    subtotal = sum((i.total for i in items.values()), vc.ZERO)
    rows = []
    for pk, qty in sorted(wanted.items()):
        item = items[pk]
        amount = vc.money(item.price * vc.Decimal(str(qty)) * sale.total / subtotal)
        rows.append({'item_id': pk, 'product_id': item.product_id, 'name': item.name, 'qty': qty,
                     'amount': str(amount), 'cost': None if item.cost is None else str(item.cost)})
    total = sum((vc.Decimal(r['amount']) for r in rows), vc.ZERO)
    left = sale.total - sum((r.total for r in sale.returns.all()), vc.ZERO)
    everything = all(abs(done.get(i.pk, 0) + wanted.get(i.pk, 0) - i.qty) < 1e-9 for i in items.values())
    if everything or total > left:          # rounding ka farq aakhri wapsi mein
        rows[-1]['amount'] = str(vc.Decimal(rows[-1]['amount']) + left - total)
        total = left

    credit = vc.ZERO
    if sale.payment_method == 'udhaar' and sale.customer_id:
        credit = min(total, max(vc.balance(sale.customer), vc.ZERO))

    for row in rows:
        item = items[row['item_id']]
        before, _ = vc._stock(item.product, warehouse)
        skip, back = done.get(item.pk, 0), row['qty']
        for batch_id, used in reversed(item.batches):   # jo batch aakhir mein liya, pehle wapas
            gone = min(skip, used)
            skip -= gone
            take = min(used - gone, back)
            if take > 0:
                StockBatch.objects.filter(pk=batch_id).update(remaining_qty=F('remaining_qty') + take)
                back -= take
        Inventory.update_stock(item.product, row['qty'], warehouse)
        vc._log(profile, item.product, 'add', row['qty'], before, before + row['qty'], 'counter_return')

    last = VendorCounterReturn.objects.filter(vendor=vendor).order_by('-return_no').first()
    ret = VendorCounterReturn.objects.create(
        vendor=vendor, sale=sale, return_no=(last.return_no + 1) if last else 1, client_uuid=key,
        method=method, reason=reason, total=total, credit=credit, items=rows)
    return ret, True
