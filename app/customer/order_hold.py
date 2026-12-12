"""
Guest Step 6: bade guest order ka asal hold (awaiting_call).

Bada guest order (GUEST_CONFIRM_ABOVE se upar) awaiting_call=True ke saath banta hai. Jab tak admin
"Call confirmed" na dabaye vendor ko ye order list / poll / counts / notification / action kisi mein nahi dikhta.
"""
import logging

from django.db import transaction
from django.utils.timezone import now

logger = logging.getLogger(__name__)


def visible_to_vendor(qs):
    """Vendor ke har orders queryset par lagao: hold wale orders nikal do."""
    return qs.filter(awaiting_call=False)


def release_hold(order, user=None):
    """Hold hatao (call confirm ya cancel par). True = flag hata, False = pehle se hata hua tha."""
    if not order.awaiting_call:
        return False
    order.awaiting_call = False
    order.call_confirmed_at = now()
    return True


def notify_vendor_after_release(order_id):
    """Commit ke baad vendor ko wahi notification jo normal order par jati hai (fail ho to admin ka kaam na ruke)."""
    def run():
        try:
            from ..models import SaleOrder
            from . import store_orders
            order = SaleOrder.objects.select_related('customer', 'vendor').filter(pk=order_id).first()
            if order is not None and order.status == 'pending' and not order.awaiting_call:
                store_orders.notify_vendor_new_order(order)
        except Exception:
            logger.exception('call-confirm: vendor notify failed (order %s)', order_id)
    transaction.on_commit(run)
