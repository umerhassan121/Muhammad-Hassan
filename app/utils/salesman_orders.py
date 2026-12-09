"""Salesman Route Step 3: salesman order banane ka saara hisaab (pages sirf yahan se bulayein).

  create_salesman_order(salesman, customer, lines, po_number='', note='')
      lines = [(product_id, qty)]. Rate hamesha server se. Return: SaleOrder (pending).
      30 second ke andar dobara bheja jaye to purana order lautta hai (order.is_duplicate = True).
  mark_no_order(salesman, customer, note='')
      Aaj ki visit 'no_order'. Return: RouteVisit.

Har ghalat soorat mein SalesmanOrderError (message salesman ko dikhane ke liye), aur DB mein kuch nahi badalta.
"""
import logging
from datetime import timedelta

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from ..customer import store_orders
from ..models import Customer, SaleOrder, SaleOrderItem
from ..models.trade.routes import RouteStop, RouteVisit
from ..security.salesman_access import (
    can_take_orders, is_route_admin, my_routes, today)
from .admin_alerts import alert_admins
from .credit import check_credit
from .default_warehouse import get_default_warehouse
from .order_approval import ApprovalError
from .salesman_auto_approve import try_auto_approve
from .wholesale_cart import MAX_QTY, ZERO, parse_qty, price_lines

logger = logging.getLogger(__name__)

DUPLICATE_SECONDS = 30


class SalesmanOrderError(ApprovalError):
    """Order / visit na ban sake: message salesman ko dikhane ke liye."""


def _locked_shop_and_route(salesman, customer):
    """Transaction ke andar: customer row lock + jaanch. Return (customer, route ya None)."""
    if not can_take_orders(salesman):
        raise SalesmanOrderError('You are not allowed to take salesman orders.')
    customer = Customer.objects.select_for_update().get(pk=customer.pk)
    if not customer.is_wholesale:
        raise SalesmanOrderError('This is not a wholesale shop.')
    stop = (RouteStop.objects.filter(customer=customer, route__in=my_routes(salesman))
            .select_related('route').first())
    if stop is None and not is_route_admin(salesman):
        raise SalesmanOrderError('This shop is not on your route.')
    return customer, stop.route if stop else None


def _build_cart(lines):
    """[(product_id, qty)] -> {pid: {'product_id', 'quantity'}}. Ek product do baar ho to qty jama."""
    cart = {}
    for product_id, raw_qty in lines or []:
        qty = parse_qty(raw_qty)
        if qty is None or not str(product_id).isdigit():
            raise SalesmanOrderError('Enter a valid product and quantity.')
        pid = int(product_id)
        item = cart.setdefault(str(pid), {'product_id': pid, 'quantity': 0})
        item['quantity'] = round(item['quantity'] + qty, 3)
        if item['quantity'] > MAX_QTY:
            raise SalesmanOrderError('The quantity is too large.')
    if not cart:
        raise SalesmanOrderError('The order has no items.')
    return cart


def create_salesman_order(salesman, customer, lines, po_number='', note='', client_uuid=None):
    cart = _build_cart(lines)
    po_number = (po_number or '').strip()[:50]
    note = (note or '').strip()[:300]

    with transaction.atomic():
        # Customer lock pehle: ek dukan ke do order saath saath credit / duplicate guard se na guzrein
        customer, route = _locked_shop_and_route(salesman, customer)

        if client_uuid:
            same = SaleOrder.objects.filter(client_uuid=client_uuid).first()
            if same:
                if same.salesman_id != salesman.pk:
                    raise SalesmanOrderError('This order could not be sent.')
                same.is_duplicate = True
                return same

        # uuid wale order par 30 second guard nahi: offline ke do alag order saath sync ho sakte hain
        recent = None if client_uuid else SaleOrder.objects.filter(
            customer=customer, salesman=salesman, order_source='salesman', status='pending',
            created_at__gte=timezone.now() - timedelta(seconds=DUPLICATE_SECONDS)).first()
        if recent:
            recent.is_duplicate = True
            return recent

        warehouse = get_default_warehouse()
        if not warehouse:
            raise SalesmanOrderError('No warehouse found. Please contact the admin.')

        priced, subtotal, problem = price_lines(customer, cart)
        if problem:
            bad = next(ln for ln in priced if ln['error'])
            raise SalesmanOrderError('Product #%s: %s' % (bad['product_id'], bad['error']))
        for ln in priced:
            cart[str(ln['product_id'])]['name'] = ln['product'].name

        stock_error = store_orders.check_and_lock_stock(cart, warehouse)
        if stock_error:
            raise SalesmanOrderError(stock_error)

        ok, credit_msg = check_credit(customer, subtotal)
        if not ok:
            raise SalesmanOrderError(credit_msg)

        order = SaleOrder.objects.create(
            customer=customer, warehouse=warehouse, order_date=timezone.now(), status='pending',
            order_source='salesman', salesman=salesman, route=route, client_uuid=client_uuid, created_by=salesman,
            vendor=None, payment_method='credit', delivery_fee=ZERO,
            customer_po_number=po_number or None,
            delivery_address=customer.address or '',
            notes='SALESMAN ORDER' + (f'\n{note}' if note else ''))
        for ln in priced:
            SaleOrderItem.objects.create(order=order, product_id=ln['product_id'],
                                         qty=ln['qty'], price=ln['price'])

        if route is not None:          # bina route wali dukan (sirf admin) ki visit nahi banti
            visit, _ = RouteVisit.objects.get_or_create(
                visit_date=today(), route=route, customer=customer)
            visit.salesman = salesman
            visit.status = 'ordered'
            visit.order = order
            visit.save()

        transaction.on_commit(lambda: _after_commit(order))
    order.is_duplicate = False
    return order


def _after_commit(order):
    """Order save hone ke baad: chhota order (setting ON ho) khud manzoor, warna admin ko 'manzoori ka intezar'."""
    if not try_auto_approve(order.pk):
        notify_new_salesman_order(order)


def mark_no_order(salesman, customer, note=''):
    with transaction.atomic():
        customer, route = _locked_shop_and_route(salesman, customer)
        if route is None:
            raise SalesmanOrderError('This shop is not on any active route.')
        visit, _ = RouteVisit.objects.get_or_create(
            visit_date=today(), route=route, customer=customer)
        if visit.status == 'ordered':
            raise SalesmanOrderError('An order for this shop has already been made today.')
        visit.salesman = salesman
        visit.status = 'no_order'
        visit.note = (note or '').strip()[:255]
        visit.save()
    return visit


def notify_new_salesman_order(order):
    """Admins ko notification: salesman, route aur dukan ka naam. Order kabhi nahi rukta."""
    try:
        shop = order.customer.shop_name or order.customer.name
        salesman = order.salesman.get_full_name() or order.salesman.get_username()
        route = order.route.name if order.route else 'No route'
        alert_admins(f'🧾 New salesman order #{order.order_no}',
                     f'{shop}: Rs {order.total_after_discount():,.0f}. Salesman: {salesman}, '
                     f'Route: {route}. Waiting for approval.',
                     link=reverse('sale_order_detail', args=[order.pk]), kind='info', category='orders')
    except Exception:
        logger.exception('salesman order notification failed (order %s)', order.pk)
