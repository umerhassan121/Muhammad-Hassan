"""orders - part of views_customer_portal (split from the old single file; logic unchanged)."""

import json
import logging

from django.shortcuts import render, redirect, get_object_or_404
from ...shop_flags import flag_required, shop_flag
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.utils.timezone import now
from django.db import transaction
from decimal import Decimal
from ...models import CompanyInfo, SaleOrder, Notification
from ...decorators import customer_login_required
from ...security.security_utils import safe_error
from .. import store_orders, address_change

logger = logging.getLogger('app.customer.views_customer_portal')


@flag_required('order_tracking_enabled')
def track_order(request):
    """This page used to show order details to anyone who typed an order or bill number.
    It now sends the visitor to the tracking page that also asks for the phone number."""
    from django.shortcuts import redirect
    from django.urls import reverse
    from urllib.parse import urlencode
    order_no = request.GET.get('order_no', '').strip()[:50] or request.GET.get('bill_no', '').strip()[:50]
    url = reverse('track_order_public')
    if order_no:
        url += '?' + urlencode({'order_no': order_no})
    return redirect(url)

@customer_login_required
def my_orders(request):
    from django.core.paginator import Paginator
    
    if not hasattr(request.user, 'customer_profile'):
        messages.error(request, 'This page is for customers only')
        return redirect('shop_home')
    
    customer = request.user.customer_profile.customer
    store_orders.expire_if_due()
    
    status_filter = request.GET.get('status', '')[:20]
    
    orders = SaleOrder.objects.filter(customer=customer).order_by('-order_date')
    if status_filter == 'delivered':
        orders = orders.filter(status__in=['delivered', 'invoiced'])
    elif status_filter:
        orders = orders.filter(status=status_filter)
    
    all_orders = SaleOrder.objects.filter(customer=customer)
    stats = {
        'total': all_orders.count(),
        'pending': all_orders.filter(
            status__in=['pending', 'confirmed', 'processing', 'ready']
        ).count(),
        'delivered': all_orders.filter(status__in=['delivered', 'invoiced']).count(),
        'cancelled': all_orders.filter(status='cancelled').count(),
    }
    
    paginator = Paginator(orders, 10)
    page = request.GET.get('page', 1)
    page_obj = paginator.get_page(page)
    for _o in page_obj:           # sirf display: invoiced = delivered
        if _o.status == 'invoiced':
            _o.status = 'delivered'
    
    company = CompanyInfo.objects.first()
    cart = request.session.get('cart', {})
    
    context = {
        'company_name': company.name if company else 'Shop',
        'company': company,
        'orders': page_obj,
        'page_obj': page_obj,
        'stats': stats,
        'status_filter': status_filter,
        'cart_count': sum(item['quantity'] for item in cart.values()),
        'page_title': 'My Orders',
    }
    return render(request, 'customer_portal/my_orders.html', context)






@customer_login_required
def _delivery_otp_for(order, rider_di):
    """Customer ko dikhane wala delivery code: switch ON, rider ka order chal raha ho (abhi deliver nahi hua)."""
    if not shop_flag('rider_delivery_otp_required'):
        return ''
    if not rider_di or rider_di.status not in ('assigned', 'picked_up', 'in_transit'):
        return ''
    from .. import delivery_otp
    return delivery_otp.code_for(order)


def _tip_ctx(order, customer, rider_di):
    """Order page par tip ka card: dena ho to presets + wallet balance, de chuka ho to raqam."""
    from .. import rider_tips
    from ..offers import wallet_balance
    from ...models import RiderTip
    out = {'tip': None, 'can_tip': False, 'tip_presets': rider_tips.PRESETS, 'tip_wallet': None}
    if not rider_di or rider_di.status != 'delivered':
        return out
    out['tip'] = RiderTip.objects.filter(sale_order=order).first()
    if out['tip'] is None and rider_tips.enabled():
        out['can_tip'] = True
        out['tip_wallet'] = wallet_balance(customer)
    return out


def order_detail_customer(request, order_id):
    if not hasattr(request.user, 'customer_profile'):
        messages.error(request, 'Access denied')
        return redirect('shop_home')
    
    customer = request.user.customer_profile.customer
    
    store_orders.expire_unaccepted_orders(order_id=order_id)   # waqt guzar gaya ho to abhi cancel
    order = get_object_or_404(SaleOrder, id=order_id, customer=customer)
    items = order.items.all().select_related('product')

    # Invoice ban jane ke baad status 'invoiced' hota hai; customer ko "Delivered" hi dikhao (sirf display)
    if order.status == 'invoiced':
        order.status = 'delivered'

    from ...models import DeliveryInfo, OrderDispute, OrderReview
    from .. import disputes as dispute_logic
    review = OrderReview.objects.filter(sale_order=order).first()
    dispute = OrderDispute.objects.filter(sale_order=order).first()
    can_dispute, _dispute_why = (False, '') if dispute else dispute_logic.can_open_dispute(order)
    rider_di = DeliveryInfo.objects.filter(sale_order=order, rider__isnull=False).select_related('rider').first()
    
    status_steps = [
        ('pending', '⏳', 'Order Placed'),
        ('confirmed', '✅', 'Confirmed'),
        ('processing', '⚙️', 'Processing'),
        ('ready', '📦', 'Ready to Ship'),
        ('partially_delivered', '🚚', 'Partially Delivered'),
        ('delivered', '🎉', 'Delivered'),
    ]
    
    current_index = 0
    for i, (status, icon, label) in enumerate(status_steps):
        if order.status == status:
            current_index = i
            break
    
    total_amount = sum(item.total_amt for item in items)
    
    company = CompanyInfo.objects.first()
    cart = request.session.get('cart', {})

    # ✅ Store ki maloomat; reject hua ho to refund note + doosre stores
    is_store_order = bool(order.vendor_id)
    store_rejected = is_store_order and order.status == 'cancelled' and bool(order.reject_reason)
    
    context = {
        'company_name': company.name if company else 'Shop',
        'company': company,
        'order': order,
        'items': items,
        'total_amount': total_amount,
        'is_store_order': is_store_order,
        'store_name': store_orders.store_name(order.vendor_id) if is_store_order else '',
        'grand_total': store_orders.order_payable_total(order),
        'cash_due': store_orders.order_cash_due(order),
        'store_rejected': store_rejected,
        'accept_deadline': store_orders.accept_deadline(order) if is_store_order else None,
        'refund_note': store_orders.refund_note(order) if store_rejected else '',
        'suggested_stores': store_orders.suggest_other_stores(order) if store_rejected else [],
        'status_steps': status_steps,
        'current_index': current_index,
        'cart_count': sum(item['quantity'] for item in cart.values()),
        'page_title': f'Order #{order.order_no}',
        'review': review,
        'can_review': order.status in ('delivered', 'invoiced') and review is None and (is_store_order or rider_di is not None),
        'review_rider': (rider_di.rider if (rider_di and rider_di.status == 'delivered')
                         else (order.big_vehicle_driver if (order.status in ('delivered', 'invoiced')
                                                             and order.big_vehicle_state == 'approved'
                                                             and order.big_vehicle_driver_id) else None)),
        'rider_di': rider_di,
        'delivery_otp': _delivery_otp_for(order, rider_di),
        **_tip_ctx(order, customer, rider_di),
        'failure': order.delivery_failures.exclude(status='closed').first(),
        'dispute': dispute,
        'can_dispute': can_dispute,
        'dispute_reasons': OrderDispute.REASON_CHOICES,
        'dispute_window_hours': dispute_logic.window_hours(),
    }
    return render(request, 'customer_portal/order_detail.html', context)






@transaction.atomic
@flag_required('customer_can_cancel_orders')
@customer_login_required
@require_POST
def cancel_order_customer(request, order_id):
    if not hasattr(request.user, 'customer_profile'):
        return JsonResponse({'success': False, 'message': 'Access denied'})
    
    customer = request.user.customer_profile.customer
    
    try:
        order = SaleOrder.objects.select_for_update().get(
            id=order_id, customer=customer
        )
    except SaleOrder.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Order not found'})
    
    cancellable_statuses = ['pending'] if order.vendor_id else ['pending', 'confirmed']
    if order.vendor_id and order.status == 'confirmed':
        return JsonResponse({
            'success': False,
            'message': 'The store has already accepted the order. To cancel, please contact the store.'
        })
    if order.status not in cancellable_statuses:
        return JsonResponse({
            'success': False,
            'message': f'The order cannot be cancelled (status: {order.get_status_display()})'
        })
    
    try:
        reason = request.POST.get('reason', 'Customer requested cancellation')[:500]
        
        order.status = 'cancelled'
        order.save()
        
        profile = request.user.customer_profile
        profile.record_failed_order(
            f"Cancelled order #{order.order_no}: {reason}"
        )
        
        try:
            from django.contrib.auth.models import User
            admins = User.objects.filter(is_superuser=True)
            for admin in admins:
                Notification.send(
                    user=admin,
                    title=f'❌ Order Cancelled - #{order.order_no}',
                    message=f'Customer: {customer.name}\nReason: {reason}',
                    notification_type='warning',
                    category='orders',
                    priority='low',
                )
        except Exception:
            pass

        # Vendor ko bhi batao (pehle sirf admin ko jata tha): order ab na banayen
        try:
            if order.vendor_id:
                from .. import store_orders as _so
                prof = _so.get_store_profile(order.vendor_id)
                if prof:
                    from ..vendor_access import notify_users
                    for target in notify_users(prof):
                        _so._notify_event(target, 'order_cancelled_vendor',
                                          {'order_no': order.order_no,
                                           'reason': f'The customer cancelled before you accepted. Reason: {reason}'},
                                          '/shop/vendor/orders/?tab=done')
        except Exception as exc:
            logger.error('Cancel vendor notify error: %s', exc)
        try:                                   # B: vendor app push on customer cancel
            if order.vendor_id:
                from .. import vendor_push
                vendor_push.notify_order_cancelled(order.pk)
        except Exception:
            logger.exception('Vendor push (cancel) hook error')

        return JsonResponse({
            'success': True,
            'message': f'Order #{order.order_no} cancelled',
        })
    except Exception as e:
        logger.error(f"Cancel order error: {e}")
        return JsonResponse({'success': False, 'message': safe_error(e)})






@customer_login_required
def order_success_page(request, order_id):
    if not hasattr(request.user, 'customer_profile'):
        return redirect('shop_home')
    
    customer = request.user.customer_profile.customer
    
    try:
        order = SaleOrder.objects.get(id=order_id, customer=customer)
    except SaleOrder.DoesNotExist:
        messages.error(request, 'Order not found')
        return redirect('my_orders')
    
    items = order.items.all().select_related('product')
    total_amount = sum(item.total_amt for item in items)
    
    company = CompanyInfo.objects.first()
    
    context = {
        'company_name': company.name if company else 'Shop',
        'company': company,
        'order': order,
        'customer': customer,
        'items': items,
        'total_amount': total_amount,
        'cart_count': 0,
        'page_title': f'Order #{order.order_no} Placed!',
    }
    return render(request, 'customer_portal/order_success_auto.html', context)






@customer_login_required
@require_POST
def change_order_address(request, order_id):
    """Customer apne pending order ka address badle (profile ka address nahi badalta).
    Store accept kar le to nahi badal sakta."""
    if not hasattr(request.user, 'customer_profile'):
        messages.error(request, 'Access denied')
        return redirect('shop_home')
    customer = request.user.customer_profile.customer
    order = get_object_or_404(SaleOrder, id=order_id, customer=customer)

    new_addr = ' '.join((request.POST.get('address') or '').split())[:500]
    if not new_addr:
        messages.error(request, 'Address likhna zaroori hai.')
        return redirect('order_detail_customer', order_id=order.id)

    with transaction.atomic():
        order = SaleOrder.objects.select_for_update().get(pk=order.pk)
        if not order.can_change_address():
            messages.error(request, 'Store order accept kar chuka hai, ab address nahi badal sakta. Store se rabta karein.')
            return redirect('order_detail_customer', order_id=order.id)
        old_addr = order.ship_address()
        fee_msg = ''
        from ..views_live_tracking import parse_coords
        coords = parse_coords(request.POST.get('lat'), request.POST.get('lng'))
        if new_addr != old_addr or coords:
            old_fee = Decimal(order.delivery_fee or 0)
            dist_fee, dist_err = address_change.distance_plan(order, new_addr, coords)
            if dist_err:
                messages.error(request, dist_err)
                return redirect('order_detail_customer', order_id=order.id)
            if dist_fee is not None:
                new_fee, fee_changed = dist_fee, dist_fee != old_fee
            else:
                new_fee, fee_changed = address_change.fee_for_change(order, old_addr, new_addr)
            order.delivery_address = new_addr
            # Naya pin mila to wahi, warna purana pin naye address ka nahi raha
            order.delivery_lat, order.delivery_lng = (coords if coords else (None, None))
            fields = ['delivery_address', 'delivery_lat', 'delivery_lng', 'notes', 'updated_at']
            if fee_changed:
                if Decimal(order.advance_payment or 0) == old_fee:      # advance = delivery charges
                    order.advance_payment = new_fee
                    fields.append('advance_payment')
                order.delivery_fee = new_fee
                fields.append('delivery_fee')
                fee_msg = f' Delivery fee Rs. {old_fee:,.0f} se Rs. {new_fee:,.0f} ho gayi.'
            order.notes = (order.notes or '') + address_change.note_line(
                old_addr, new_addr, old_fee, new_fee, now().strftime('%d %b %H:%M'))
            order.save(update_fields=fields)
            address_change.notify_vendor(order, old_addr, new_addr, old_fee, new_fee)
    messages.success(request, '✅ Is order ka address update ho gaya.' + fee_msg)
    return redirect('order_detail_customer', order_id=order.id)






@customer_login_required
@require_POST
def update_delivery_address(request):
    from ...models import CustomerAddress
    
    if not hasattr(request.user, 'customer_profile'):
        return JsonResponse({'success': False, 'message': 'Login required'})
    
    try:
        data = json.loads(request.body) if request.body else request.POST
        
        full_name = data.get('full_name', '').strip()
        phone = data.get('phone', '').strip()
        address_line_1 = data.get('address_line_1', '').strip()
        city = data.get('city', '').strip()
        postal_code = data.get('postal_code', '').strip()
        landmark = data.get('landmark', '').strip()
        
        if not full_name:
            return JsonResponse({'success': False, 'message': 'Full name is required'})
        if not phone:
            return JsonResponse({'success': False, 'message': 'Phone number is required'})
        if not address_line_1:
            return JsonResponse({'success': False, 'message': 'Address is required'})
        if not city:
            return JsonResponse({'success': False, 'message': 'City is required'})
        
        import re
        phone_clean = phone.replace(' ', '').replace('-', '')
        if not re.match(r'^(\+92|92|0)?3\d{9}$', phone_clean):
            return JsonResponse({'success': False, 'message': 'Sahi phone number daalein'})
        
        profile = request.user.customer_profile
        customer = profile.customer
        
        customer.name = full_name
        customer.contact_number = phone
        customer.address = f"{address_line_1}, {city}" + (f", {postal_code}" if postal_code else "")
        customer.save()
        
        default_addr = CustomerAddress.objects.filter(
            customer=customer,
            is_default=True
        ).first()
        
        if default_addr:
            default_addr.full_name = full_name
            default_addr.phone = phone
            default_addr.address_line_1 = address_line_1
            default_addr.city = city
            default_addr.postal_code = postal_code
            default_addr.landmark = landmark
            default_addr.save()
        else:
            CustomerAddress.objects.create(
                customer=customer,
                address_type='home',
                full_name=full_name,
                phone=phone,
                address_line_1=address_line_1,
                city=city,
                postal_code=postal_code,
                landmark=landmark,
                is_default=True,
            )
        
        return JsonResponse({
            'success': True,
            'message': '✅ Address updated!',
            'address': {
                'full_name': full_name,
                'phone': phone,
                'address_line_1': address_line_1,
                'city': city,
                'postal_code': postal_code,
                'landmark': landmark,
                'full_address': customer.address,
            }
        })
        
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Update address error: {e}")
        return JsonResponse({'success': False, 'message': safe_error(e)})
