"""checkout - part of views_customer_portal (split from the old single file; logic unchanged)."""

import logging

from django.shortcuts import render, redirect
from ...shop_flags import flag_required, shop_flag
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.utils.timezone import now
from django.db import transaction
from decimal import Decimal
from datetime import timedelta
from ...models import Product, CompanyInfo, CustomerProfile, SaleOrder, SaleOrderItem, Notification
from ...decorators import customer_login_required
from .. import store_orders, drop_pin, cart_options, offers, substitution, coupons as coupon_logic
from ...models.trade.product_options import resolve_selection

from .helpers import calculate_cart_data, check_otp_verified, get_empty_customer, get_otp_remaining_seconds

logger = logging.getLogger('app.customer.views_customer_portal')


@flag_required('shop_ordering_enabled')
def checkout(request):
    """Checkout: login customer ka purana page; login na ho aur guest order on ho to guest form."""
    from .guest_checkout import guest_checkout_enabled, guest_checkout_page
    if not request.user.is_authenticated and guest_checkout_enabled():
        return guest_checkout_page(request)
    return _checkout_member(request)       # login nahi + guest band: customer_login_required login par bhejta hai


@customer_login_required
def _checkout_member(request):
    """Checkout page — with delivery options (login customer, purana flow bilkul wahi)"""
    cart = request.session.get('cart', {})
    if not cart:
        messages.warning(request, 'Cart is empty!')
        return redirect('shop_home')
    
    profile = None
    customer = None
    skip_otp = False
    
    if hasattr(request.user, 'customer_profile'):
        try:
            profile = request.user.customer_profile
            customer = profile.customer
            skip_otp = profile.should_skip_order_otp()
        except Exception as e:
            logger.error(f"Checkout profile error: {e}")
            profile = None
            customer = None
    
    if customer is None:
        customer = get_empty_customer()
    
    # ✅ Get delivery type
    delivery_type = request.session.get('delivery_type', 'standard')
    
    # ✅ Calculate with delivery system
    data = calculate_cart_data(cart, customer=customer, delivery_type=delivery_type)
    
    buy_now_mode = request.session.get('buy_now_mode', False)
    buy_now_product_id = request.session.get('buy_now_product_id')
    
    order_verified = check_otp_verified(request)
    
    otp_remaining_seconds, otp_obj = get_otp_remaining_seconds(request)
    otp_is_active = otp_remaining_seconds > 0 and not order_verified
    
    if order_verified:
        otp_remaining_seconds = 0
        otp_is_active = False
    
    otp_masked_email = ''
    if otp_obj and customer.email:
        email = customer.email
        if '@' in email:
            name, domain = email.split('@')
            otp_masked_email = f"{name[:2]}***@{domain}"
        else:
            otp_masked_email = email
    
    payment_methods = [
        ('cod', '💵 Cash on Delivery', 'Ghar par cash dein'),
    ]

    # Coupon / Pro delivery / wallet (sirf login customer ke liye; guest ka khali customer nahi)
    offer = offers.prepare(cart, data, profile.customer if profile else None, request.session)
    
    company = CompanyInfo.objects.first()
    
    context = {
        'company_name': company.name if company else 'Shop',
        'company': company,
        'cart_items': data['cart_items'],
        'subtotal': data['subtotal'],
        'delivery_charges': offer['delivery'],
        'total_amount': offer['total'],
        'offer': offer,
        'coupons_on': shop_flag('shop_coupons_enabled'),
        'delivery_info': data['delivery_info'],
        'delivery_options': data['delivery_options'],
        'free_delivery_progress': data['free_delivery_progress'],
        'store': data['store'],
        'selected_delivery': delivery_type,
        'cart_count': sum(item['quantity'] for item in cart.values()),
        'customer': customer,
        'saved_addresses': (list(customer.addresses.all()[:6]) if customer is not None and hasattr(customer, 'addresses') else []),
        'has_drop_pin': drop_pin.read_pin(request.session) is not None,   # map pin lagi hai ya nahi (checkout ka pin box)
        'profile': profile,
        'skip_otp': skip_otp,
        'order_verified': order_verified,
        'payment_methods': payment_methods,
        'otp_remaining_seconds': otp_remaining_seconds,
        'otp_is_active': otp_is_active,
        'otp_masked_email': otp_masked_email,
        'buy_now_mode': buy_now_mode,
        'buy_now_product_id': buy_now_product_id,
    }
    return render(request, 'customer_portal/checkout.html', context)






@transaction.atomic
@flag_required('shop_ordering_enabled')
@customer_login_required
@require_POST
def place_order(request):
    """Order place karo — with delivery charges"""
    from django.contrib.auth.models import User
    
    try:
        from app.utils.email_helper import send_customer_order_email, send_admin_order_notification
    except ImportError:
        send_customer_order_email = None
        send_admin_order_notification = None
    
    try:
        profile = None
        if hasattr(request.user, 'customer_profile'):
            try:
                profile = CustomerProfile.objects.select_for_update().get(
                    pk=request.user.customer_profile.pk
                )
            except CustomerProfile.DoesNotExist:
                messages.error(request, '❌ Customer profile not found')
                return redirect('checkout')
        
        if not profile:
            messages.error(request, '❌ Customer profile not found')
            return redirect('checkout')

        if profile.is_suspended:
            messages.error(request, '⛔ Aap ka account suspend hai, order nahi ho sakta.')
            return redirect('shop_home')
        
        if not profile.should_skip_order_otp():
            otp_verified = check_otp_verified(request)
            if not otp_verified:
                messages.error(request, '❌ Verify the OTP first')
                return redirect('checkout')
        
        customer = profile.customer
        payment_method = request.POST.get('payment_method', 'cod')
        delivery_type = request.POST.get('delivery_type', 'standard')
        
        valid_methods = ['cod']  # sirf Cash on Delivery
        if payment_method not in valid_methods:
            payment_method = 'cod'
        
        valid_delivery = ['standard', 'express', 'pickup']
        if delivery_type not in valid_delivery:
            delivery_type = 'standard'
        
        cart = request.session.get('cart', {})
        if not cart:
            messages.error(request, 'Cart is empty!')
            return redirect('shop_home')
        
        from ...utils.default_warehouse import get_default_warehouse
        warehouse = get_default_warehouse()
        if not warehouse:
            messages.error(request, 'There is no warehouse!')
            return redirect('shop_home')
        
        product_ids = [item['product_id'] for item in cart.values()]
        products = Product.objects.in_bulk(product_ids)
        
        for key, item in cart.items():
            if not products.get(item['product_id']):
                messages.error(request, f'Product not found: {item["name"]}')
                return redirect('cart_view')
            # Options abhi bhi theek hain? (khatam / hata diye gaye option par order na bane)
            _chosen, _extras, opt_error = resolve_selection(
                products[item['product_id']], item.get('option_ids') or [])
            if opt_error:
                messages.error(request, f'{item["name"]}: {opt_error}. Remove it from the cart and choose again.')
                return redirect('cart_view')
        
        # 🔒 Stock lock: inventory rows lock + pending orders ginkar check (overselling se bachao)
        stock_error = store_orders.check_and_lock_stock(cart, warehouse)
        if stock_error:
            messages.error(request, stock_error)
            return redirect('cart_view')
        
        recent_order = SaleOrder.objects.filter(
            customer=customer,
            created_at__gte=now() - timedelta(seconds=30),
            status='pending'
        ).first()
        
        if recent_order:
            messages.warning(
                request,
                f'Your order #{recent_order.order_no} has already been placed!'
            )
            return redirect('my_orders')
        
        # ✅ Calculate delivery
        cart_data = calculate_cart_data(cart, customer=customer, delivery_type=delivery_type)
        delivery_charges = cart_data['delivery_charges']

        # ✅ Store ke qaide: band store / minimum order / mixed cart
        scheduled_for = store_orders.session_schedule(request.session)
        store_error = store_orders.validate_cart_for_order(cart, cart_data['subtotal'], scheduled_for)
        if store_error:
            messages.error(request, store_error)
            return redirect('cart_view')

        # ✅ Offers: coupon + Pro delivery + wallet (customer row / coupon row lock)
        summary = offers.prepare(cart, cart_data, customer, request.session, lock=True)
        if summary['coupon_code'] and summary['coupon_error']:
            request.session.pop(coupon_logic.SESSION_KEY, None)
            request.session.modified = True
            messages.error(request, '🏷️ ' + summary['coupon_error'] + ' Coupon removed. Please check the total again.')
            return redirect('checkout')
        delivery_charges = summary['delivery']
        
        # ✅ Create order
        order = SaleOrder.objects.create(
            **{**store_orders.store_order_fields(cart, cart_data, payment_method), 'delivery_fee': delivery_charges},
            customer=customer,
            warehouse=warehouse,
            order_date=now(),
            status='pending',
            scheduled_for=scheduled_for,
            notes=(
                f"🌐 WEB ORDER\n"
                f"Payment: {payment_method}\n"
                f"Delivery: {delivery_type}\n"
                f"Delivery Charge: Rs. {delivery_charges}\n"
                f"Time: {cart_data['delivery_info']['time_estimate']}"
                + substitution.note_line(request.session, cart)
            ),
            **offers.order_fields(summary),
            **drop_pin.order_fields(request.session),
            delivery_address=(getattr(customer, 'address', '') or '').strip(),
            advance_payment=delivery_charges,  # Delivery charges as advance
            created_by=request.user if request.user.is_authenticated else None,
        )
        
        total_amount = Decimal('0.00')
        order_summary = []
        
        for key, item in cart.items():
            product_id = item['product_id']
            quantity = item['quantity']
            price = Decimal(str(item['price']))
            product = products.get(product_id)

            # Options dobara jaanchein (vendor ne option khatam ya price tabdeel kar di ho sakti hai)
            chosen, new_extras, opt_error = resolve_selection(product, item.get('option_ids') or [])
            if opt_error:
                raise ValueError(f'{product.name}: {opt_error}. Cart se hata kar dobara chunein.')
            old_extras = Decimal(str(item.get('options_extra', 0) or 0))
            price = price - old_extras + new_extras
            
            SaleOrderItem.objects.create(
                order=order,
                product=product,
                qty=quantity,
                price=price,
                options_text=cart_options.options_text(chosen),
                options_key=cart_options.order_line_key([o.id for o in chosen], item.get('note')),
                options_extra=new_extras,
                note=cart_options.clean_note(item.get('note')),
            )
            
            item_total = price * quantity
            total_amount += item_total
            
            order_summary.append({
                'name': product.name + (f' ({cart_options.options_text(chosen)})' if chosen else ''),
                'qty': quantity,
                'price': float(price),
                'total': float(item_total),
            })
        
        # ✅ Final total with delivery (coupon discount ke baad)
        final_total = total_amount - summary['discount'] + delivery_charges

        from .. import tax as _tax
        _tax.stamp_order(order)
        # ✅ Coupon ka istemal likho, wallet se paisa kato, session saaf
        offers.finalize(order, summary, customer, request.session)
        from ..sponsored import record_order        # sponsored click ke baad ka order (galti ho to order nahi rukta)
        record_order(request, order)

        # ✅ Vendor ko naye order ki khabar
        store_orders.notify_vendor_new_order(order)
        try:                                   # B: shop traffic analytics
            from ..shop_traffic import log_order
            log_order(request, order)
        except Exception:
            logger.exception('shop_traffic order')
        
        profile.record_successful_order()
        
        # ✅ Clear session
        request.session.pop('order_verified', None)
        request.session.pop('order_verified_at', None)
        request.session.pop('order_otp_phone', None)
        request.session.pop('order_otp_id', None)
        request.session.pop('order_token', None)
        request.session.pop('buy_now_mode', None)
        request.session.pop('buy_now_product_id', None)
        request.session.pop('delivery_type', None)
        request.session['cart'] = {}
        request.session.pop('scheduled_for', None)
        request.session.modified = True
        request.session.save()
        
        company = CompanyInfo.objects.first()
        company_name_str = company.name if company else 'Shop'

        # ✅ Notify admins
        try:
            admins = User.objects.filter(is_superuser=True)
            for admin in admins:
                Notification.send(
                    user=admin,
                    title=f'🛒 New Web Order - {customer.name}',
                    message=(
                        f'Order #{order.order_no}\n'
                        f'Amount: Rs. {final_total:,.2f}\n'
                        f'Delivery: {delivery_type} (Rs. {delivery_charges:,.2f})\n'
                        f'Phone: {customer.contact_number}\n'
                        f'Items: {len(order_summary)}'
                    ),
                    notification_type='sale',
                    category='sales',
                    link=f'/orders/sale/{order.id}/'
                )
        except Exception as e:
            logger.error(f"Notification error: {e}")

        # ✅ Send emails
        if send_customer_order_email or send_admin_order_notification:
            try:
                customer_email = getattr(customer, 'email', None)
                customer_address = getattr(customer, 'address', 'N/A')
                customer_phone = getattr(customer, 'contact_number', 'N/A')

                if customer_email and send_customer_order_email:
                    send_customer_order_email(
                        recipient_email=customer_email,
                        order_no=order.order_no,
                        customer_name=customer.name,
                        order_summary=order_summary,
                        total_amount=float(final_total),
                        payment_method=payment_method,
                        address=customer_address
                    )

                admin_emails = list(
                    User.objects.filter(is_superuser=True, is_active=True, email__gt='')
                    .values_list('email', flat=True)
                )

                if admin_emails and send_admin_order_notification:
                    admin_order_link = request.build_absolute_uri(f'/orders/sale/{order.id}/')
                    send_admin_order_notification(
                        admin_emails=admin_emails,
                        order_no=order.order_no,
                        customer_name=customer.name,
                        customer_phone=customer_phone,
                        total_amount=float(final_total),
                        items_count=len(order_summary),
                        payment_method=payment_method,
                        order_link=admin_order_link
                    )
            except Exception as e:
                logger.error(f"Order email sending error: {e}")

        # ✅ WhatsApp
        try:
            from ...whatsapp_utils import WhatsAppSender
            if customer.contact_number:
                WhatsAppSender.send_order_confirmation(
                    customer.contact_number,
                    order.order_no,
                    float(final_total),
                    order_summary
                )
        except Exception as e:
            logger.error(f"WhatsApp error: {e}")
        
        context = {
            'company_name': company_name_str,
            'company': company,
            'order': order,
            'customer': customer,
            'order_summary': order_summary,
            'total_amount': final_total,
            'subtotal': total_amount,
            'delivery_charges': delivery_charges,
            'delivery_type': delivery_type,
            'delivery_info': cart_data['delivery_info'],
            'payment_method': payment_method,
            'cart_count': 0,
        }
        return render(request, 'customer_portal/order_success.html', context)
        
    except Exception as e:
        logger.error(f"Order placement error: {e}")
        import traceback
        traceback.print_exc()
        messages.error(request, 'There was a problem with the order. Please try again.')
        return redirect('cart_view')
