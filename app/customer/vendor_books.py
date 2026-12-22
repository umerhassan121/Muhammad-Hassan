"""Vendor purchase aur kharch ka hisaab. Stock maujooda `vendor_stock.adjust_stock` se hi badalta hai."""
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from ..models import Product, VendorExpense, VendorProfile, VendorPurchase
from . import vendor_stock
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


@transaction.atomic
def add_purchase(profile, user, product_id, supplier, qty, unit_cost, purchase_date=None, note='', request_key=''):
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
    status, data = vendor_stock.adjust_stock(profile, int(product_id), 'add', amount, reason='purchase',
                                             note=f'Supplier: {supplier}', warehouse=_stock_warehouse(),
                                             source='purchase')
    if status != 'ok':
        raise BooksError(data.get('error') or 'Stock update nahi ho saka.')
    product = Product.objects.get(pk=int(product_id), vendor=profile.vendor)
    return VendorPurchase.objects.create(
        profile=profile, product=product, product_name=product.name[:200], supplier=supplier, qty=amount,
        unit_cost=cost, purchase_date=day, note=(note or '').strip()[:200], request_key=request_key,
        created_by=user)


@transaction.atomic
def cancel_purchase(profile, purchase_id):
    """Ghalat entry wapas: stock kam hota hai. Maal bik chuka ho (stock kam ho) to cancel nahi hota."""
    row = VendorPurchase.objects.select_for_update().filter(pk=purchase_id, profile=profile).first()
    if row is None:
        raise BooksError('Ye purchase nahi mili.')
    if row.cancelled_at:
        return row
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
