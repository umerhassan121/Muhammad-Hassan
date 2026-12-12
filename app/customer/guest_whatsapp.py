"""
Guest (GST-) customer ko WhatsApp par order updates: order mila, rider nikla, delivered.

Guest ke paas app / push token nahi hota, is liye Meta Cloud API ke Utility templates se message jata hai.
Template ke variable: {{1}} = order number, {{2}} = tracking link (/shop/track/g/<token>/).

Settings (khali ho to wo message nahi jata, baqi sab waisa hi chalta hai):
    WHATSAPP_GUEST_RECEIVED_TEMPLATE   order mil gaya
    WHATSAPP_GUEST_ONWAY_TEMPLATE      rider order le kar nikla (picked_up / in_transit)
    WHATSAPP_GUEST_DELIVERED_TEMPLATE  order pahunch gaya
(phone id / token wahi jo OTP ke liye hain: WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_ACCESS_TOKEN)

Hook: customer_push.notify_order_event (onway / delivered, wahi events jin par push jati hai) aur guest order
banne ke baad (received). Sirf GST- customer ko jata hai; registered customer ko push jati hi hai.
Dedupe: wahi order + wahi event dobara nahi (cache). Fail ho to order / status ka kaam kabhi nahi rukta.
"""
import logging
import threading

from django.conf import settings
from django.core.cache import cache

from ..utils import whatsapp_otp

logger = logging.getLogger(__name__)

DEDUPE_SECONDS = 7 * 24 * 3600
EVENT_SETTING = {
    'received': 'WHATSAPP_GUEST_RECEIVED_TEMPLATE',
    'onway': 'WHATSAPP_GUEST_ONWAY_TEMPLATE',
    'delivered': 'WHATSAPP_GUEST_DELIVERED_TEMPLATE',
}
# customer_push ke event -> guest WhatsApp event
PUSH_EVENT_MAP = {'order_on_the_way': 'onway', 'order_delivered': 'delivered'}


def _spawn(fn):
    """Background thread (WhatsApp ka HTTP 8 second tak ruk sakta hai, request nahi rukni chahiye). Tests isay patch karte hain."""
    threading.Thread(target=fn, name='guest-whatsapp', daemon=True).start()


def template_for(event):
    name = EVENT_SETTING.get(event)
    return (getattr(settings, name, '') or '').strip() if name else ''


def notify(order_id, event, tracking_url=''):
    """event: received | onway | delivered. Kabhi exception nahi uthati."""
    try:
        if not template_for(event):
            return                                        # template tay nahi: kuch nahi bhejna
        _spawn(lambda: _send(order_id, event, tracking_url))
    except Exception:
        logger.exception('guest whatsapp (%s) could not be queued for order %s', event, order_id)


def notify_from_push_event(order_id, push_event):
    ev = PUSH_EVENT_MAP.get(push_event)
    if ev:
        notify(order_id, ev)


def _send(order_id, event, tracking_url=''):
    key = f'gwa:{order_id}:{event}'
    claimed = False
    try:
        from ..models import SaleOrder
        from . import views_guest_order as guest
        template = template_for(event)
        if not template:
            return
        order = SaleOrder.objects.select_related('customer').filter(pk=order_id).first()
        if order is None or not guest.is_guest_order(order):
            return                                        # registered / ERP customer ko WhatsApp nahi
        phone = (order.customer.contact_number or '').strip()
        if not phone:
            return
        url = tracking_url or guest.track_url(None, order)
        if not cache.add(key, 1, DEDUPE_SECONDS):
            return                                        # ye event pehle ja chuka
        claimed = True
        ok, err = whatsapp_otp.send_template(phone, template, [order.order_no, url])
        if not ok:
            cache.delete(key)                             # agli koshish (agla event / dobara trigger) mumkin rahe
            claimed = False
            logger.warning('guest whatsapp %s failed for order %s: %s', event, order_id, err)
    except Exception:
        if claimed:
            cache.delete(key)
        logger.exception('guest whatsapp %s failed for order %s', event, order_id)
