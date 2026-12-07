"""Wholesale Step 6: apni gari se delivery (challan banana, dispatch, receive).

  create_challan(order, user, requested=None, vehicle=None, notes='', dispatch=False)
      order ki baqi qty mein se challan. requested {product_id: qty}; None = jitna baqi hai sab.
      Baqi se zyada qty par ChallanError. Order row lock hoti hai (do challan ek saath baqi se zyada na jayen).
  dispatch_challan(challan, user)    challan 'dispatched' + customer ko notification (gari no, driver phone, items)
  receive_challan(challan, user)     customer ko maal mil gaya (received_at)

Order ka status DeliveryChallan.save() / order.update_delivery_status() pehle ki tarah khud badalta hai.
"""
import logging

from django.db import transaction
from django.db.models import Sum
from django.utils.timezone import now

from . import challan_rules as rules

logger = logging.getLogger(__name__)

CHALLAN_ORDER_STATUSES = ('confirmed', 'processing', 'ready', 'partially_delivered')


class ChallanError(Exception):
    """Challan na ban sake / dispatch na ho sake: message staff ko dikhane ke liye."""


def order_quantities(order):
    """Return (ordered {pid: qty}, delivered {pid: qty}, names {pid: name}) is order ke."""
    from ..models import DeliveryChallanItem

    ordered, names = {}, {}
    for it in order.items.select_related('product').order_by('id'):
        ordered[it.product_id] = ordered.get(it.product_id, 0) + it.qty
        names.setdefault(it.product_id, it.product.name)
    delivered = {
        row['product_id']: row['t'] or 0
        for row in DeliveryChallanItem.objects.filter(challan__order=order)
        .values('product_id').annotate(t=Sum('qty'))
    }
    return ordered, delivered, names


def pending_rows(order):
    """Order detail ke challan form ke liye: [{'product_id', 'name', 'ordered', 'delivered', 'pending'}] (sirf baqi > 0)."""
    ordered, delivered, names = order_quantities(order)
    pending = rules.pending_by_product(ordered, delivered)
    return [{'product_id': pid, 'name': names[pid], 'ordered': ordered[pid],
             'delivered': delivered.get(pid, 0), 'pending': pending[pid]} for pid in pending]


def create_challan(order, user, requested=None, vehicle=None, notes='', dispatch=False):
    """Challan banao. requested: {product_id: qty} (None = sab baqi). Return challan."""
    from ..models import DeliveryChallan, DeliveryChallanItem, SaleOrder

    if dispatch and vehicle is None:
        raise ChallanError('Dispatch karne ke liye pehle gari chunein.')
    with transaction.atomic():
        locked = SaleOrder.objects.select_for_update().get(pk=order.pk)
        if locked.status not in CHALLAN_ORDER_STATUSES:
            raise ChallanError(f'Order "{locked.get_status_display()}" hai. Challan sirf Confirmed / Processing / '
                               f'Ready / Partially Delivered order par ban sakta hai.')
        ordered, delivered, names = order_quantities(locked)
        pending = rules.pending_by_product(ordered, delivered)
        if not pending:
            raise ChallanError('Is order ka sara maal pehle hi challan mein ja chuka hai.')
        if requested is None:
            requested = dict(pending)
        else:
            requested = {pid: q for pid, q in requested.items() if q}
            for pid, qty in requested.items():
                if pid not in pending:
                    raise ChallanError(f'{names.get(pid, "#%s" % pid)}: is order mein baqi qty nahi.')
                if qty > pending[pid] + rules.EPS:
                    raise ChallanError(f'{names.get(pid, "#%s" % pid)}: baqi sirf {rules.fmt_qty(pending[pid])} '
                                       f'hai, {rules.fmt_qty(qty)} nahi bhej sakte.')
            if not requested:
                raise ChallanError('Kam az kam ek item ki qty likhein.')

        lines = [(it.pk, it.product_id, it.qty, it.price) for it in locked.items.order_by('id')]
        parts = rules.allocate_lines(lines, delivered, requested)

        challan = DeliveryChallan.objects.create(
            order=locked, customer=locked.customer, warehouse=locked.warehouse, reason='sale',
            vehicle=vehicle, notes=(notes or '').strip()[:500] or None, created_by=user)
        for _line_id, pid, qty, price, line_qty, left_after in parts:
            item = DeliveryChallanItem.objects.create(
                challan=challan, product_id=pid, order_qty=line_qty, qty=qty, price=price,
                notes=f'Order: {locked.order_no}')
            # save() pending_qty ko sirf is challan se nikalta hai; yahan order ka asal baqi likho
            DeliveryChallanItem.objects.filter(pk=item.pk).update(pending_qty=left_after)
        locked.update_delivery_status()
    order.refresh_from_db()
    if dispatch:
        dispatch_challan(challan, user)
        challan.refresh_from_db()
    return challan


def dispatch_challan(challan, user):
    """Challan ko 'Dispatched' karo aur customer ko khabar do. Dobara dispatch nahi hota."""
    from ..models import DeliveryChallan

    with transaction.atomic():
        locked = DeliveryChallan.objects.select_for_update().select_related('vehicle').get(pk=challan.pk)
        if locked.dispatched_at:
            raise ChallanError('Ye challan pehle hi dispatch ho chuka hai.')
        if not (locked.vehicle_id or locked.vehicle_no):
            raise ChallanError('Dispatch se pehle challan par gari chunein.')
        if not locked.items.exists():
            raise ChallanError('Challan mein koi item nahi.')
        locked.dispatched_at = now()
        locked.save(update_fields=['dispatched_at'])
    challan.refresh_from_db()
    notify_dispatch(challan)
    return challan


def receive_challan(challan, user):
    """Customer ko maal mil gaya: received_at likho. Dispatch ke baghair nahi ho sakta."""
    from ..models import DeliveryChallan

    with transaction.atomic():
        locked = DeliveryChallan.objects.select_for_update().get(pk=challan.pk)
        if not locked.dispatched_at:
            raise ChallanError('Pehle challan dispatch karein.')
        if locked.received_at:
            raise ChallanError('Is challan ki receiving pehle likhi ja chuki hai.')
        locked.received_at = now()
        locked.save(update_fields=['received_at'])
    challan.refresh_from_db()
    return challan


def notify_dispatch(challan):
    """Customer ko: gari ka number, driver ka phone, kaun si items aur qty ja rahi hain. Order kabhi nahi rukta."""
    try:
        from django.urls import reverse
        from ..customer.store_orders import _customer_user, _notify

        order = challan.order
        user = _customer_user(order) if order else None
        if not user:
            return
        link = None
        try:
            if order.order_source == 'wholesale_portal':
                link = reverse('wh_order_detail', args=[order.pk])
            else:
                link = reverse('order_detail_customer', args=[order.pk])
        except Exception:
            link = None
        rows = [(i.product.name, i.qty) for i in challan.items.select_related('product')]
        driver = ' '.join(x for x in (challan.driver_name, challan.driver_contact) if x) or '-'
        message = (f'Gari: {challan.vehicle_no or "-"}. Driver: {driver}. '
                   f'Maal: {rules.summary_text(rows)}.')
        _notify(user, f'🚚 Challan {challan.challan_no} rawana ho gaya', message,
                link=link, kind='info', category='orders')
    except Exception:
        logger.exception('challan dispatch notification failed (challan %s)', getattr(challan, 'pk', None))
