"""Salesman item 3: dukan par payment wasooli (pages / admin sirf yahan se bulayein).

  create_collection(salesman, customer, amount, method, note='')
      Salesman wasooli likhta hai. Status 'pending'; KHATA NAHI BADALTA.
      Wahi route check (dukan salesman ke route mein), amount 0 se zyada, 30 second ka duplicate guard.
      30 second ke andar wahi dukan / raqam / method dobara aaye to purani wasooli lautti hai
      (collection.is_duplicate = True).
  verify_collection(collection, user)
      Admin verify kare: tab CustomerPayment banti hai, bills (purane pehle) par paid chadhta hai aur cash
      balance mein raqam aati hai (customer ledger wali "Receive payment" screen jaisa hisaab).
  reject_collection(collection, user, reason)
      Wajah ke sath reject; khata, bills aur cash kuch nahi badalte.
  collection_totals(users, from_date, to_date)
      Report ke liye: verified / pending / rejected ka jama.

Har ghalat soorat mein CollectionError (message dikhane ke liye) aur DB mein kuch nahi badalta.
"""
import logging
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from ..models import Customer, CustomerPayment, PaymentMethod, Sale
from ..models.trade.routes import SalesmanCollection
from .order_approval import ApprovalError
from .salesman_orders import _locked_shop_and_route

logger = logging.getLogger(__name__)

DUPLICATE_SECONDS = 30
MAX_AMOUNT = Decimal('99999999.99')
CENT = Decimal('0.01')
METHOD_CHOICES = dict(SalesmanCollection.METHODS)
# SalesmanCollection.method -> PaymentMethod.name (customer ledger wali screen ke naam)
PAYMENT_METHOD_NAMES = {'cash': 'Cash', 'cheque': 'Cheque', 'bank': 'Bank Transfer'}


class CollectionError(ApprovalError):
    """Wasooli darj / verify na ho sake: message dikhane ke liye."""


def parse_amount(raw):
    """'5000' / '5,000.50' -> Decimal (2 decimals). Ghalat, 0 ya manfi par CollectionError."""
    try:
        amount = Decimal(str(raw).replace(',', '').strip())
    except (InvalidOperation, ValueError, TypeError):
        raise CollectionError('Enter a valid amount.')
    if not amount.is_finite():
        raise CollectionError('Enter a valid amount.')
    amount = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    if amount <= 0:
        raise CollectionError('The amount must be more than 0.')
    if amount > MAX_AMOUNT:
        raise CollectionError('The amount is too large.')
    return amount


def create_collection(salesman, customer, amount, method='cash', note=''):
    amount = parse_amount(amount)
    method = (method or '').strip().lower()
    if method not in METHOD_CHOICES:
        raise CollectionError('Choose the collection method (cash / cheque / bank).')
    note = (note or '').strip()[:255]

    with transaction.atomic():
        try:
            customer, route = _locked_shop_and_route(salesman, customer)
        except ApprovalError as exc:                      # page sirf CollectionError pakarta hai (warna 500)
            raise CollectionError(str(exc))

        recent = SalesmanCollection.objects.filter(
            salesman=salesman, customer=customer, amount=amount, method=method, status='pending',
            created_at__gte=timezone.now() - timedelta(seconds=DUPLICATE_SECONDS)).first()
        if recent:
            recent.is_duplicate = True
            return recent

        collection = SalesmanCollection.objects.create(
            salesman=salesman, customer=customer, route=route, amount=amount, method=method, note=note)
        transaction.on_commit(lambda: _notify_admins_new(collection.pk))
    collection.is_duplicate = False
    return collection


def _locked_pending(collection):
    locked = SalesmanCollection.objects.select_for_update().get(pk=collection.pk)
    if locked.status != 'pending':
        raise CollectionError('This collection is now %s; this action works only on Pending collections.'
                              % locked.get_status_display())
    return locked


def _forbid_self(locked, user):
    if locked.salesman_id and user is not None and locked.salesman_id == getattr(user, 'pk', None):
        raise CollectionError('You cannot verify or reject your own collection.')


def verify_collection(collection, user):
    """Pending wasooli -> verified. CustomerPayment banti hai, bills par paid chadhta hai, cash aata hai."""
    from .sale_cash import post_sale_cash

    with transaction.atomic():
        locked = _locked_pending(collection)
        _forbid_self(locked, user)
        customer = Customer.objects.select_for_update().get(pk=locked.customer_id)
        outstanding = customer.adjusted_outstanding_balance()
        if locked.amount > outstanding:
            raise CollectionError('The amount is more than the shop outstanding (Rs %s).' % f'{outstanding:,.2f}')

        method, _ = PaymentMethod.objects.get_or_create(
            name=PAYMENT_METHOD_NAMES[locked.method], defaults={'is_active': True})

        # Bills par purane pehle (customer ledger wali "Receive payment" screen jaisa FIFO)
        remaining = locked.amount
        posted = []
        for sale in Sale.objects.select_for_update().filter(customer=customer).order_by('sale_date', 'pk'):
            if remaining <= 0:
                break
            owed = sale.total_amount() - sale.paid
            if owed <= 0:
                continue
            take = min(remaining, owed)
            sale.paid += take
            sale.save()
            remaining -= take
            posted.append((sale, take))
        label = locked.salesman.get_full_name() or locked.salesman.get_username() if locked.salesman else '-'
        for sale, take in posted:
            post_sale_cash(sale, take, user,
                           f'Salesman collection {locked.receipt_no}: {customer.name} - Sale #{sale.bill_no}')
        if remaining > 0:        # outstanding return se kam nikla: bacha hissa kisi bill ka nahi
            from ..models import CashBalance
            CashBalance.update_balance(
                amount=remaining, transaction_type='deposit', user=user,
                description=f'Salesman collection {locked.receipt_no}: {customer.name} - advance / extra')

        payment = CustomerPayment.objects.create(
            customer=customer, sale=None, amount=locked.amount,        # ledger screen ki FIFO wali payment jaisa
            payment_date=timezone.now(), payment_method=method, reference_no=locked.receipt_no,
            notes=(f'Salesman collection ({label})' + (f': {locked.note}' if locked.note else '')),
            created_by=user)
        locked.payment = payment
        locked.status = 'verified'
        locked.verified_by = user
        locked.verified_at = timezone.now()
        locked.save()
    collection.refresh_from_db()
    _notify_salesman(collection, f'Collection {collection.receipt_no} verified',
                     f'Collection of Rs {collection.amount:,.0f} has been verified.', 'success')
    return collection


def reject_collection(collection, user, reason):
    reason = (reason or '').strip()
    if not reason:
        raise CollectionError('A reason for rejecting is required.')
    with transaction.atomic():
        locked = _locked_pending(collection)
        _forbid_self(locked, user)
        locked.status = 'rejected'
        locked.reject_reason = reason[:200]
        locked.verified_by = user
        locked.verified_at = timezone.now()
        locked.save()
    collection.refresh_from_db()
    _notify_salesman(collection, f'Collection {collection.receipt_no} rejected',
                     f'Reason: {collection.reject_reason}', 'warning')
    return collection


def collection_totals(users, from_date, to_date):
    """Salesman users ki wasooli (likhne ki tareekh ke hisaab se): {'verified', 'pending', 'rejected'}."""
    from django.db.models import Sum
    rows = (SalesmanCollection.objects
            .filter(salesman__in=users, created_at__date__gte=from_date, created_at__date__lte=to_date)
            .order_by().values('status').annotate(t=Sum('amount')))
    out = {'verified': Decimal('0.00'), 'pending': Decimal('0.00'), 'rejected': Decimal('0.00')}
    for r in rows:
        out[r['status']] = r['t'] or Decimal('0.00')
    return out


def day_summary(salesman, day):
    """Salesman ke ek din ki wasooli: list + totals (din ke aakhir ki summary)."""
    items = list(SalesmanCollection.objects.filter(salesman=salesman, created_at__date=day)
                 .select_related('customer').order_by('created_at', 'id'))
    totals = {'cash': Decimal('0.00'), 'cheque': Decimal('0.00'), 'bank': Decimal('0.00'),
              'all': Decimal('0.00'), 'verified': Decimal('0.00'), 'pending': Decimal('0.00')}
    for c in items:
        if c.status == 'rejected':
            continue
        totals[c.method] += c.amount
        totals['all'] += c.amount
        if c.status in ('verified', 'pending'):
            totals[c.status] += c.amount
    return items, totals


# ------------------------------------------------------------------ notifications
def _notify_admins_new(collection_id):
    try:
        from .admin_alerts import alert_admins
        c = SalesmanCollection.objects.select_related('customer', 'salesman').get(pk=collection_id)
        who = (c.salesman.get_full_name() or c.salesman.get_username()) if c.salesman else '-'
        shop = c.customer.shop_name or c.customer.name
        alert_admins(f'New collection {c.receipt_no}',
                     f'{who}: Rs {c.amount:,.0f} from {shop} ({c.get_method_display()}). Waiting for verification.',
                     link=reverse('sm_collections_admin'), kind='info', category='payments')
    except Exception:
        logger.exception('salesman collection admin notification failed (%s)', collection_id)


def _notify_salesman(collection, title, message, kind='info'):
    if not collection.salesman_id:
        return
    try:
        from ..customer.store_orders import _notify
        shop = collection.customer.shop_name or collection.customer.name
        _notify(collection.salesman, title, f'{shop}: {message}',
                link=reverse('sm_collection_receipt', args=[collection.pk]), kind=kind, category='payments')
    except Exception:
        logger.exception('salesman collection notification failed (%s)', collection.pk)
