"""Counter sale ki logic: stock kam karna, cancel, udhaar balance."""
import uuid
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from ..models import (Inventory, Product, StockBatch, Vendor, VendorCounterCustomer, VendorCounterPayment,
                      VendorCounterReturn, VendorCounterSale, VendorCounterSaleItem, VendorStockLog)
from .vendor_stock import parse_qty

ZERO = Decimal('0.00')
MAX_LINES = 100
MAX_MONEY = Decimal('100000000')


class CounterError(Exception):
    def __init__(self, msg, code='invalid'):
        super().__init__(msg)
        self.code = code


def money(raw, label='Raqam'):
    try:
        d = Decimal(str(raw).strip())
        if not d.is_finite() or d < 0 or d > MAX_MONEY:
            raise InvalidOperation
        return d.quantize(Decimal('0.01'), ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise CounterError(f'{label} sahi likhein.', 'bad_amount')


def parse_uuid(raw):
    try:
        return uuid.UUID(str(raw))
    except (ValueError, TypeError, AttributeError):
        raise CounterError('client_uuid zaroori hai.', 'bad_uuid')


def balance(customer):
    due = customer.sales.filter(cancelled_at__isnull=True).aggregate(v=Sum(F('total') - F('paid')))['v'] or ZERO
    got = customer.payments.aggregate(v=Sum('amount'))['v'] or ZERO
    back = VendorCounterReturn.objects.filter(sale__customer=customer).aggregate(v=Sum('credit'))['v'] or ZERO
    return (Decimal(due) - Decimal(got) - Decimal(back)).quantize(Decimal('0.01'))


def own_customer(vendor, pk):
    c = VendorCounterCustomer.objects.filter(pk=pk, vendor=vendor).first() if str(pk).isdigit() else None
    if c is None:
        raise CounterError('Customer nahi mila.', 'not_found')
    return c


def _clean_lines(items):
    if not isinstance(items, list) or not items or len(items) > MAX_LINES:
        raise CounterError('1 se 100 tak items dein.', 'bad_items')
    lines = {}
    for it in items:
        if not isinstance(it, dict) or not str(it.get('product_id', '')).isdigit():
            raise CounterError('Item sahi nahi.', 'bad_items')
        pid, qty = int(it['product_id']), parse_qty(it.get('qty'))
        if qty is None:
            raise CounterError('Quantity sahi likhein.', 'bad_qty')
        if pid in lines:
            raise CounterError('Ek product do dafa hai.', 'bad_items')
        price = it.get('price')
        price = None if price in (None, '') else money(price, 'Price')
        lines[pid] = (float(qty), price)
    return lines


def _take_fifo(product, warehouse, qty):
    """Purane batch pehle; kaunse batch se kitna liya, wapas do."""
    used, left = [], qty
    for b in (StockBatch.objects.select_for_update()
              .filter(product=product, warehouse=warehouse, remaining_qty__gt=0).order_by('id')):
        if left <= 1e-9:
            break
        take = min(left, b.remaining_qty)
        StockBatch.objects.filter(pk=b.pk).update(remaining_qty=F('remaining_qty') - take)
        used.append([b.pk, take])
        left -= take
    return used


def _stock(product, warehouse):
    inv = Inventory.objects.select_for_update().filter(product=product, warehouse=warehouse).first()
    return (float(inv.stock), float(inv.reserved_stock)) if inv else (0.0, 0.0)


def _log(profile, product, kind, qty, before, after, reason):
    VendorStockLog.objects.create(product=product, profile=profile, kind=kind, qty=qty, before=before,
                                  after=after, reason=reason, source='counter')


@transaction.atomic
def create_sale(profile, staff, data, warehouse):
    """Return (sale, created)."""
    key = parse_uuid(data.get('client_uuid'))
    vendor = Vendor.objects.select_for_update().get(pk=profile.vendor_id)  # sale_no aur double tap ke liye
    old = VendorCounterSale.objects.filter(vendor=vendor, client_uuid=key).first()
    if old:
        return old, False
    if not warehouse:
        raise CounterError('Shop mein warehouse set nahi hai.', 'no_warehouse')
    method = str(data.get('payment_method') or 'cash')
    if method not in dict(VendorCounterSale.PAYMENTS):
        raise CounterError('Payment cash, online ya udhaar chunein.', 'bad_payment')
    customer = own_customer(vendor, data['customer_id']) if data.get('customer_id') else None
    if method == 'udhaar' and customer is None:
        raise CounterError('Udhaar ke liye customer chunein.', 'need_customer')

    rows, subtotal = [], ZERO
    for pid, (qty, price) in sorted(_clean_lines(data.get('items')).items()):
        product = Product.objects.select_for_update().filter(pk=pid, vendor=vendor).first()
        if product is None or product.approval_status != 'approved':
            raise CounterError('Product nahi mila ya approved nahi.', 'not_found')
        before, reserved = _stock(product, warehouse)
        if qty > before - reserved + 1e-9:
            raise CounterError(f'{product.name}: stock kam hai. Maujooda: {max(before - reserved, 0):g}.', 'no_stock')
        if price is None:
            price = money(product.price)      # product.price discount ke BAAD ka rate hai
        if price <= 0:
            raise CounterError(f'{product.name}: price 0 se zyada ho.', 'bad_amount')
        line = money(price * Decimal(str(qty)))
        subtotal += line
        rows.append((product, qty, price, line, before))

    discount = money(data.get('discount') or 0, 'Discount')
    if discount > subtotal:
        raise CounterError('Discount total se zyada nahi ho sakta.', 'bad_amount')
    total = subtotal - discount
    paid = total
    if method == 'udhaar':
        paid = money(data.get('paid') or 0, 'Wasool raqam')
        if paid > total:
            raise CounterError('Wasool raqam total se zyada hai.', 'bad_amount')

    last = VendorCounterSale.objects.filter(vendor=vendor).order_by('-sale_no').first()
    sale = VendorCounterSale.objects.create(
        vendor=vendor, profile=profile, staff=staff, customer=customer, client_uuid=key,
        sale_no=(last.sale_no + 1) if last else 1, payment_method=method,
        discount=discount, total=total, paid=paid)
    for product, qty, price, line, before in rows:
        used = _take_fifo(product, warehouse, qty)
        Inventory.update_stock(product, -qty, warehouse)
        VendorCounterSaleItem.objects.create(sale=sale, product=product, name=product.name, qty=qty, price=price,
                                             total=line, cost=product.purchase_rate, batches=used)
        _log(profile, product, 'minus', qty, before, before - qty, 'counter_sale')
    return sale, True


@transaction.atomic
def cancel_sale(vendor, pk, warehouse):
    sale = VendorCounterSale.objects.select_for_update().filter(pk=pk, vendor=vendor).first()
    if sale is None:
        raise CounterError('Sale nahi mili.', 'not_found')
    if sale.cancelled_at:
        return sale
    if sale.returns.exists():
        raise CounterError('This sale has a return. Return the remaining items from the Returns screen.', 'has_return')
    if not warehouse:
        raise CounterError('Shop mein warehouse set nahi hai.', 'no_warehouse')
    for item in sale.items.select_related('product').order_by('product_id'):
        before, _ = _stock(item.product, warehouse)
        for batch_id, qty in item.batches:
            StockBatch.objects.filter(pk=batch_id).update(remaining_qty=F('remaining_qty') + qty)
        Inventory.update_stock(item.product, item.qty, warehouse)
        _log(sale.profile, item.product, 'add', item.qty, before, before + item.qty, 'counter_cancel')
    sale.cancelled_at = timezone.now()
    sale.save(update_fields=['cancelled_at'])
    return sale


@transaction.atomic
def add_payment(vendor, customer_id, data):
    key = parse_uuid(data.get('client_uuid'))
    customer = own_customer(vendor, customer_id)
    VendorCounterCustomer.objects.select_for_update().get(pk=customer.pk)
    if not customer.payments.filter(client_uuid=key).exists():
        amount = money(data.get('amount'))
        if amount <= 0 or amount > balance(customer):
            raise CounterError('Raqam 0 se zyada aur baqaya se kam ya barabar ho.', 'bad_amount')
        VendorCounterPayment.objects.create(customer=customer, amount=amount, client_uuid=key)
    return customer


# ---------------------------------------------------------------- reports (online ke numbers se alag)
def period_sales(vendor, start, end):
    """[start, end) ki counter sales, cancelled chhor kar."""
    return (VendorCounterSale.objects.filter(vendor=vendor, cancelled_at__isnull=True,
                                             created_at__gte=start, created_at__lt=end)
            .select_related('customer').order_by('-created_at', '-id'))


def period_returns(vendor, start, end):
    return (VendorCounterReturn.objects.filter(vendor=vendor, created_at__gte=start, created_at__lt=end)
            .select_related('sale__customer').order_by('-created_at', '-id'))


def summary(vendor, start, end):
    out = {'count': 0, 'total': ZERO, 'cash': ZERO, 'online': ZERO, 'udhaar': ZERO}
    for s in period_sales(vendor, start, end):
        out['count'] += 1
        out['total'] += s.total
        out[s.payment_method] += s.total
    out['returns'] = ZERO
    for r in period_returns(vendor, start, end):
        out['returns'] += r.total
        out['total'] -= r.total
        out['udhaar'] -= r.credit
        out[r.method] -= r.total - r.credit
    out['wasooli'] = (VendorCounterPayment.objects.filter(customer__vendor=vendor, created_at__gte=start,
                                                          created_at__lt=end).aggregate(v=Sum('amount'))['v'] or ZERO)
    return {k: (v if k == 'count' else float(v)) for k, v in out.items()}


def days(vendor, start, end):
    out = {}
    for s in period_sales(vendor, start, end):
        d = out.setdefault(timezone.localtime(s.created_at).date(), [0, ZERO])
        d[0] += 1
        d[1] += s.total
    for r in period_returns(vendor, start, end):
        out.setdefault(timezone.localtime(r.created_at).date(), [0, ZERO])[1] -= r.total
    return [{'date': k.isoformat(), 'count': n, 'total': float(t)} for k, (n, t) in sorted(out.items(), reverse=True)]


def profit(vendor, start, end, average_costs):
    """(sales, cogs, bina cost wali sales). Discount items par hisse ke mutabiq. Cost: purchase average, warna
    sale ke waqt ka purchase_rate."""
    sales = cogs = unknown = ZERO
    for s in period_sales(vendor, start, end).prefetch_related('items'):
        items = list(s.items.all())
        gross = sum((i.total for i in items), ZERO)
        sales += s.total
        for i in items:
            cost = average_costs.get(i.product_id, i.cost)
            if cost is None:
                unknown += i.total * s.total / gross
            else:
                cogs += Decimal(cost) * Decimal(str(i.qty))
    for r in period_returns(vendor, start, end):
        sales -= r.total
        for i in r.items:
            cost = average_costs.get(i['product_id'], i['cost'])
            if cost is None:
                unknown -= Decimal(i['amount'])
            else:
                cogs -= Decimal(cost) * Decimal(str(i['qty']))
    q = Decimal('0.01')
    return sales.quantize(q), cogs.quantize(q), unknown.quantize(q)
