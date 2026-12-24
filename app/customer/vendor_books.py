"""Vendor purchase aur kharch ka hisaab. Stock maujooda `vendor_stock.adjust_stock` se hi badalta hai."""
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from ..models import (Product, VendorExpense, VendorProfile, VendorPurchase, VendorPurchasePayment,
                      VendorPurchaseReturn, VendorSupplier)
from . import vendor_stock
from .vendor_commission import commission_percent, reprice_open_batches
from .views_vendor_portal import MAX_PRICE, _stock_warehouse


class BooksError(Exception):
    """Vendor ko dikhane wali saaf wajah."""


def _cost(raw, label='Khareed qeemat'):
    try:
        value = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError):
        value = None
    if value is None or not value.is_finite() or value <= 0 or value > Decimal(str(MAX_PRICE)):
        raise BooksError(f'{label} sahi likhein (0 se zyada).')
    return value.quantize(Decimal('0.01'))


def _date(raw):
    if not raw:
        return timezone.localdate()
    try:
        value = date.fromisoformat(str(raw).strip())
    except ValueError:
        raise BooksError('Tareekh sahi likhein.')
    if value > timezone.localdate() or value.year < 2000:
        raise BooksError('Tareekh aaj ya is se pehle ki honi chahiye.')
    return value


def _set_sale_price(profile, product_id, raw, cost):
    """Purchase ke saath sale price (discount se pehle). Naye (bina price) product ke liye zaroori."""
    product = Product.objects.select_for_update().filter(pk=product_id, vendor=profile.vendor).first()
    if product is None:
        return                                        # adjust_stock khud 'nahi mila' batata hai
    if raw in (None, ''):
        if product.price <= 0:
            raise BooksError('Naye product ka sale price likhein.')
        return
    price = _cost(raw, 'Sale price')
    if price < cost:
        raise BooksError('Sale price cost se kam nahi ho sakta.')
    first_time = product.price <= 0
    product.original_price = price
    product.price = price
    product._image_processed = True
    if first_time and product.approval_status == 'approved':
        product.is_active = True
    product.save()
    reprice_open_batches(product, price, product.discount_percentage or 0, commission_percent(profile))


@transaction.atomic
def add_purchase(profile, user, product_id, supplier, qty, unit_cost, purchase_date=None, note='', request_key='', bill_key='', bill_no='', sale_price=None):
    """Purchase likho aur stock barhao. Wahi request_key dobara aaye to kuch nahi badalta."""
    VendorProfile.objects.select_for_update().get(pk=profile.pk)          # double tap ek ke baad ek
    request_key = (request_key or '').strip()[:64]
    if request_key:
        old = VendorPurchase.objects.filter(profile=profile, request_key=request_key).first()
        if old:
            return old
    supplier = (supplier or '').strip()[:100]
    if not supplier:
        raise BooksError('Supplier ka naam likhein.')
    cost = _cost(unit_cost)
    day = _date(purchase_date)
    amount = vendor_stock.parse_qty(qty)
    if amount is None:
        raise BooksError('Quantity sahi likhein.')
    if not str(product_id or '').isdigit():
        raise BooksError('Product chunein.')
    _set_sale_price(profile, int(product_id), sale_price, cost)
    status, data = vendor_stock.adjust_stock(profile, int(product_id), 'add', amount, reason='purchase',
                                             note=f'Supplier: {supplier}', warehouse=_stock_warehouse(),
                                             source='purchase')
    if status != 'ok':
        raise BooksError(data.get('error') or 'Stock update nahi ho saka.')
    product = Product.objects.get(pk=int(product_id), vendor=profile.vendor)
    # Latest kharid rate hi product ka cost price hai (profit report isi se banti hai)
    Product.objects.filter(pk=product.pk).update(purchase_rate=cost)
    return VendorPurchase.objects.create(
        profile=profile, product=product, product_name=product.name[:200], supplier=supplier, qty=amount,
        unit_cost=cost, purchase_date=day, note=(note or '').strip()[:200], request_key=request_key,
        bill_key=(bill_key or '').strip()[:64], bill_no=(bill_no or '').strip()[:30], created_by=user)


@transaction.atomic
def cancel_purchase(profile, purchase_id):
    """Ghalat entry wapas: stock kam hota hai. Maal bik chuka ho (stock kam ho) to cancel nahi hota."""
    row = VendorPurchase.objects.select_for_update().filter(pk=purchase_id, profile=profile).first()
    if row is None:
        raise BooksError('Ye purchase nahi mili.')
    if row.cancelled_at:
        return row
    if row.returns.exists():
        raise BooksError('Is item ki wapsi ho chuki hai, is liye cancel nahi hota. Baqi maal bhi Return se wapas karein.')
    if row.product_id:
        status, data = vendor_stock.adjust_stock(profile, row.product_id, 'minus', row.qty, reason='correction',
                                                 note=f'Purchase #{row.pk} cancel', warehouse=_stock_warehouse(),
                                                 source='purchase')
        if status != 'ok':
            raise BooksError(data.get('error') or 'Cancel nahi ho saka.')
    row.cancelled_at = timezone.now()
    row.save(update_fields=['cancelled_at'])
    return row


@transaction.atomic
def return_purchase(profile, user, purchase_id, qty, request_key=''):
    """Supplier ko wapsi: stock kam, bill ki raqam kam. Kharidi aur mojooda stock se zyada nahi."""
    VendorProfile.objects.select_for_update().get(pk=profile.pk)
    request_key = (request_key or '').strip()[:64]
    if request_key:
        old = VendorPurchaseReturn.objects.filter(profile=profile, request_key=request_key).first()
        if old:
            return old
    row = VendorPurchase.objects.select_for_update().filter(pk=purchase_id, profile=profile).first()
    if row is None:
        raise BooksError('Ye purchase nahi mili.')
    if row.cancelled_at:
        raise BooksError('Cancel hui purchase wapas nahi hoti.')
    amount = vendor_stock.parse_qty(qty)
    if amount is None or amount <= 0:
        raise BooksError('Quantity sahi likhein.')
    left = row.qty - row.returned_qty
    if amount > left:
        raise BooksError(f'Zyada se zyada {left.normalize():f} wapas ho sakta hai.')
    if not row.product_id:
        raise BooksError('Product delete ho chuka hai, wapsi nahi ho sakti.')
    status, data = vendor_stock.adjust_stock(profile, row.product_id, 'minus', amount, reason='correction',
                                             note=f'Purchase #{row.pk} return', warehouse=_stock_warehouse(),
                                             source='purchase')
    if status != 'ok':
        raise BooksError(data.get('error') or 'Wapsi nahi ho saki.')
    return VendorPurchaseReturn.objects.create(profile=profile, purchase=row, qty=amount,
                                               return_date=timezone.localdate(), request_key=request_key,
                                               created_by=user)


def bill_totals(profile, bill_keys):
    """{bill_key: {total, paid, last_payment_id}}. Cancel hue item aur payment shamil nahi."""
    keys = {k for k in bill_keys if k}
    out = {k: {'total': Decimal('0'), 'paid': Decimal('0'), 'last_payment_id': None} for k in keys}
    for row in VendorPurchase.objects.filter(profile=profile, bill_key__in=keys, cancelled_at__isnull=True
                                             ).prefetch_related('returns'):
        out[row.bill_key]['total'] += row.net_total
    for pay in VendorPurchasePayment.objects.filter(profile=profile, bill_key__in=keys,
                                                    cancelled_at__isnull=True).order_by('id'):
        out[pay.bill_key]['paid'] += pay.amount
        out[pay.bill_key]['last_payment_id'] = pay.pk
    return out


def supplier_dues(profile):
    """[(supplier, baqi)] sab bills ka. Manfi = zyada diya hua. bill_key ke baghair purani entries shamil nahi."""
    supplier_of, dues = {}, {}
    rows = VendorPurchase.objects.filter(profile=profile).exclude(bill_key='')
    for row in rows.order_by('id').prefetch_related('returns'):
        name = supplier_of.setdefault(row.bill_key, row.supplier)
        if not row.cancelled_at:
            dues[name] = dues.get(name, Decimal('0')) + row.net_total
    for pay in VendorPurchasePayment.objects.filter(profile=profile, cancelled_at__isnull=True):
        name = supplier_of.get(pay.bill_key)
        if name:
            dues[name] = dues.get(name, Decimal('0')) - pay.amount
    return sorted((n, v) for n, v in dues.items() if v)


@transaction.atomic
def save_supplier(profile, name, phone='', address=''):
    """Naam (chhote/bare harf ka farq nahi) se dhoondo; ho to detail badlo, warna banao."""
    VendorProfile.objects.select_for_update().get(pk=profile.pk)
    name = (name or '').strip()[:100]
    if not name:
        raise BooksError('Supplier ka naam likhein.')
    row = VendorSupplier.objects.filter(profile=profile, name__iexact=name).first() \
        or VendorSupplier(profile=profile, name=name)
    row.phone = (phone or '').strip()[:20]
    row.address = (address or '').strip()[:200]
    row.save()
    return row


@transaction.atomic
def add_payment(profile, user, bill_key, amount, request_key=''):
    """Bill par payment. Baqi se zyada nahi; wahi request_key dobara aaye to dobara nahi likhta."""
    VendorProfile.objects.select_for_update().get(pk=profile.pk)
    request_key = (request_key or '').strip()[:64]
    if request_key:
        old = VendorPurchasePayment.objects.filter(profile=profile, request_key=request_key).first()
        if old:
            return old
    bill_key = (bill_key or '').strip()[:64]
    value = _cost(amount, 'Raqam')
    bill = bill_totals(profile, [bill_key]).get(bill_key)
    if not bill or bill['total'] <= 0:
        raise BooksError('Ye bill nahi mila.')
    if value > bill['total'] - bill['paid']:
        raise BooksError('Raqam baqi se zyada hai.')
    return VendorPurchasePayment.objects.create(profile=profile, bill_key=bill_key, amount=value,
                                                request_key=request_key, created_by=user)


@transaction.atomic
def cancel_payment(profile, payment_id):
    row = VendorPurchasePayment.objects.select_for_update().filter(pk=payment_id, profile=profile).first()
    if row is None:
        raise BooksError('Ye payment nahi mili.')
    if not row.cancelled_at:
        row.cancelled_at = timezone.now()
        row.save(update_fields=['cancelled_at'])
    return row


@transaction.atomic
def add_expense(profile, user, category, amount, expense_date=None, note='', request_key=''):
    """Kharch likho. Wahi request_key dobara aaye to dobara nahi likhta."""
    VendorProfile.objects.select_for_update().get(pk=profile.pk)
    request_key = (request_key or '').strip()[:64]
    if request_key:
        old = VendorExpense.objects.filter(profile=profile, request_key=request_key).first()
        if old:
            return old
    if category not in dict(VendorExpense.CATEGORY_CHOICES):
        raise BooksError('Kharch ki qism chunein.')
    value = _cost(amount, 'Raqam')
    day = _date(expense_date)
    note = (note or '').strip()[:200]
    if category == 'other' and not note:
        raise BooksError('"Doosra" ke liye note mein likhein ke kis cheez ka kharch hai.')
    return VendorExpense.objects.create(profile=profile, category=category, amount=value, expense_date=day,
                                        note=note, request_key=request_key, created_by=user)


@transaction.atomic
def cancel_expense(profile, expense_id):
    row = VendorExpense.objects.select_for_update().filter(pk=expense_id, profile=profile).first()
    if row is None:
        raise BooksError('Ye kharch nahi mila.')
    if not row.cancelled_at:
        row.cancelled_at = timezone.now()
        row.save(update_fields=['cancelled_at'])
    return row
