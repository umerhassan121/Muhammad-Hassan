"""Phase C-C: rider tip aur bari gari ka jawab (web wala hi logic)."""
from django.db import transaction

from ..models import DeliveryInfo, RiderTip, SaleOrder
from ..shop_flags import shop_flag
from . import disputes, rider_tips, store_orders
from .offers import wallet_balance
from .views_customer_api import _data, _err, _s, customer_api
from .views_customer_orders import _not_found, _ok
from .views_reviews import REVIEWABLE


def _rider(order):
    di = DeliveryInfo.objects.filter(sale_order=order, status='delivered', rider__isnull=False).first()
    return di.rider if di else None


def _extras(order, customer):
    store_orders.expire_big_vehicle_proposals(order_id=order.pk)
    order.refresh_from_db()
    tip = RiderTip.objects.filter(sale_order=order).first()
    return {
        'can_dispute': bool(shop_flag('customer_can_dispute_orders') and disputes.can_open_dispute(order)[0]),
        'dispute': order.dispute.get_status_display() if hasattr(order, 'dispute') else '',
        'reasons': list(order._meta.get_field('dispute').related_model.REASON_CHOICES),
        'can_tip': bool(tip is None and rider_tips.enabled() and order.status in REVIEWABLE and _rider(order)),
        'tipped': float(tip.amount) if tip else 0,
        'presets': list(rider_tips.PRESETS),
        'wallet': float(wallet_balance(customer)),
        'fare_pending': order.big_vehicle_state == 'proposed' and order.status != 'cancelled',
        'fare': float(order.big_vehicle_fee or 0),
    }


@customer_api(['GET', 'POST'])
def api_order_extras(request, profile, pk):
    customer = profile.customer
    order = SaleOrder.objects.filter(pk=pk, customer=customer).first()
    if order is None:
        return _not_found()
    if request.method == 'POST':
        d = _data(request)
        action = _s(d, 'action', 20)
        try:
            if action == 'tip':
                rider = _rider(order)
                if not (rider_tips.enabled() and order.status in REVIEWABLE and rider):
                    return _err('A tip cannot be given on this order', 409)
                tip = rider_tips.give_tip(order, customer, rider, _s(d, 'amount', 12))
                store_orders._notify(rider.user, f'Tip: Rs. {tip.amount:,.0f}',
                                     f'Order #{order.order_no} par tip mili.', '/shop/rider/earnings/', 'success')
            elif action == 'dispute':
                if not shop_flag('customer_can_dispute_orders'):
                    return _err('Complaints are currently disabled', 409)
                disputes.open_dispute(order, _s(d, 'reason', 30), _s(d, 'description', 2000))
                order = SaleOrder.objects.get(pk=order.pk)
            elif action in ('approve', 'decline'):
                if not store_orders.expire_big_vehicle_proposals(order_id=order.pk):
                    with transaction.atomic():
                        locked = SaleOrder.objects.select_for_update().get(
                            pk=order.pk, customer=customer, vendor__isnull=False)
                        store_orders.respond_big_vehicle(locked, approve=action == 'approve')
            else:
                return _err('Invalid action')
        except (rider_tips.TipError, store_orders.OrderActionError, disputes.DisputeError) as exc:
            return _err(str(exc), 409)
    return _ok({'extras': _extras(order, customer)})
