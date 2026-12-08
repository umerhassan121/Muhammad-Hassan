"""Wholesale Step 4: wholesale portal order ki manzoori (approve / reject).

Retail (vendor wale) flow ko ye file nahi chheerti: dono function sirf APPROVAL_SOURCES
(wholesale portal / salesman) aur status='pending' wale order par chalte hain.

  approve_order(order, user)           pending -> confirmed (stock + credit check ke baad)
  reject_order(order, user, reason)    pending -> cancelled (wajah save, reserved stock wapas)
  notify_new_wholesale_order(order)    naye wholesale_portal order par admins ko notification
                                       (Step 5 order + items banane ke baad ye chalayega)
"""
import logging
from decimal import Decimal

logger = logging.getLogger(__name__)

# Jin orders ka maal abhi invoice (stock kam) nahi hua (store_orders.OPEN_ORDER_STATUSES jaisa)
OPEN_ORDER_STATUSES = ('pending', 'confirmed', 'processing', 'ready')

# Jin orders ko admin ki manzoori chahiye
APPROVAL_SOURCES = ('wholesale_portal', 'salesman')


class ApprovalError(Exception):
    """Order manzoor / reject na ho sake: message staff ko dikhane ke liye."""


def find_shortage(need, available, names=None):
    """Pure: need {product_id: qty}, available {product_id: qty}. Pehli kami ka text, warna None."""
    names = names or {}
    for pid in sorted(need):
        have = available.get(pid, 0)
        if need[pid] > have:
            return f'Stock kam hai: {names.get(pid, "#%s" % pid)} (chahiye {need[pid]:g}, maujood {max(0, have):g})'
    return None


def _check_stock(order):
    """Order ki items par stock check (transaction ke andar chalayein). Error text ya None.

    store_orders.check_and_lock_stock ka chhota version: Inventory rows select_for_update se lock,
    available = stock - reserved_stock - dusre khule orders ki unreserved qty. Is order ki apni qty
    ginti mein nahi aati (ye already pending hai) aur iski reserved items wapas jod di jati hain.
    """
    from django.db.models import Sum
    from ..models import Inventory, SaleOrderItem

    items = list(order.items.select_related('product'))
    need, names, own_reserved = {}, {}, {}
    for it in items:
        need[it.product_id] = need.get(it.product_id, 0) + it.qty
        names.setdefault(it.product_id, it.product.name)
        if it.reserved:
            own_reserved[it.product_id] = own_reserved.get(it.product_id, 0) + it.qty

    pids = sorted(need)
    locked = {
        inv.product_id: inv
        for inv in Inventory.objects.select_for_update()
        .filter(warehouse_id=order.warehouse_id, product_id__in=pids).order_by('product_id')
    }
    available = {}
    for pid in pids:
        inv = locked.get(pid)
        stock = (inv.stock or 0) if inv else 0
        reserved = (inv.reserved_stock or 0) if inv else 0
        committed = SaleOrderItem.objects.filter(
            order__warehouse_id=order.warehouse_id, product_id=pid, reserved=False,
            order__status__in=OPEN_ORDER_STATUSES, order__converted_to_sale__isnull=True,
        ).exclude(order_id=order.pk).aggregate(t=Sum('qty'))['t'] or 0
        available[pid] = stock - (reserved - own_reserved.get(pid, 0)) - committed
    return find_shortage(need, available, names)


def _lock_pending_wholesale(order):
    from ..models import SaleOrder
    locked = SaleOrder.objects.select_for_update().get(pk=order.pk)
    if locked.order_source not in APPROVAL_SOURCES:
        raise ApprovalError('Is order ko manzoori nahi chahiye (sirf wholesale portal / salesman order).')
    if locked.status != 'pending':
        raise ApprovalError(f'Order ab "{locked.get_status_display()}" hai, sirf Pending order par ye kaam hota hai.')
    return locked


def _notify_customer(order, title, message, kind='info'):
    try:
        from django.urls import reverse
        from ..customer.store_orders import _customer_user, _notify
        user = _customer_user(order)
        if not user:                      # kai chhoti dukanon ka portal login nahi hota
            return
        link = None
        if order.order_source == 'wholesale_portal':   # portal sirf apne orders ka page kholta hai
            try:
                link = reverse('wh_order_detail', args=[order.pk])
            except Exception:
                link = None
        _notify(user, title, message, link=link, kind=kind, category='orders')
    except Exception:
        logger.exception('wholesale customer notification failed (order %s)', order.pk)


def _notify_salesman(order, title, message, kind='info'):
    if order.order_source != 'salesman' or not order.salesman_id:
        return
    try:
        from django.urls import reverse
        from ..customer.store_orders import _notify
        shop = order.customer.shop_name or order.customer.name
        _notify(order.salesman, title, f'{shop}: {message}',
                link=reverse('sm_order_detail', args=[order.pk]), kind=kind, category='orders')
    except Exception:
        logger.exception('salesman approval notification failed (order %s)', order.pk)


def approve_order(order, user):
    """Pending wholesale / salesman order -> confirmed. Stock aur credit dobara check hota hai."""
    from django.db import transaction
    from django.utils.timezone import now
    from .credit import check_credit

    with transaction.atomic():
        locked = _lock_pending_wholesale(order)
        if not locked.items.exists():
            raise ApprovalError('Order mein koi item nahi.')
        problem = _check_stock(locked)
        if problem:
            raise ApprovalError(problem)
        # Ye order pending hone ki wajah se credit_used() mein pehle se shamil hai, is liye new_amount 0
        ok, msg = check_credit(locked.customer, 0)
        if not ok:
            raise ApprovalError(msg)
        locked.status = 'confirmed'
        locked.approved_by = user
        locked.approved_at = now()
        locked.save()
    order.refresh_from_db()
    _notify_customer(order, f'Order #{order.order_no} manzoor ho gaya',
                     'Aap ka order manzoor ho gaya hai. Jald maal bheja jayega.', 'success')
    _notify_salesman(order, f'Order #{order.order_no} manzoor ho gaya', 'order manzoor ho gaya.', 'success')
    return order


def reject_order(order, user, reason):
    """Pending wholesale / salesman order -> cancelled, wajah save, reserved stock wapas."""
    from django.db import transaction

    reason = (reason or '').strip()
    if not reason:
        raise ApprovalError('Reject ki wajah likhna zaroori hai.')
    with transaction.atomic():
        locked = _lock_pending_wholesale(order)
        locked.status = 'cancelled'
        locked.reject_reason = reason[:200]
        locked.save()                       # cancelled par SaleOrder.save() reservations khud wapas karta hai
        locked.release_reservations()       # idempotent: dobara chalne par double kam nahi hota
    order.refresh_from_db()
    _notify_customer(order, f'Order #{order.order_no} reject ho gaya',
                     f'Wajah: {reason[:200]}', 'warning')
    _notify_salesman(order, f'Order #{order.order_no} reject ho gaya', f'Wajah: {reason[:200]}', 'warning')
    return order


def notify_new_wholesale_order(order):
    """Naye wholesale_portal order par admins ko notification (link: order detail page)."""
    try:
        from django.urls import reverse
        from .admin_alerts import alert_admins
        shop = getattr(order.customer, 'shop_name', '') or order.customer.name
        alert_admins(f'🏪 Naya wholesale order #{order.order_no}',
                     f'{shop}: Rs {order.total_after_discount():,.0f}. Manzoori ka intezar hai.',
                     link=reverse('sale_order_detail', args=[order.pk]), kind='info', category='orders')
    except Exception:
        logger.exception('wholesale admin notification failed (order %s)', order.pk)
