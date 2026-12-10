"""cart - part of views_customer_portal (split from the old single file; logic unchanged)."""

from app.shop_flags import shop_flag
import json
import logging

from django.shortcuts import render, redirect, get_object_or_404
from ...shop_flags import flag_required, shop_flag
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db.models import Sum
from django.urls import reverse
from decimal import Decimal
from ...models import Product, CompanyInfo, Inventory
from ...security.security_utils import safe_error
from .. import store_orders, cart_options, offers, substitution, tax
from ...models.trade.product_options import resolve_selection

from .helpers import calculate_cart_data, get_cart_count_value, get_product_final_price, store_closed_message

logger = logging.getLogger('app.customer.views_customer_portal')


@flag_required('shop_ordering_enabled')
def buy_now(request, product_id):
    """Buy Now — Single product direct checkout"""
    try:
        product = get_object_or_404(Product, id=product_id, is_active=True)

        closed_msg = store_closed_message(product)
        if closed_msg:
            messages.error(request, closed_msg)
            return redirect('shop_product_detail', pk=product.id)

        total_stock = Inventory.objects.filter(product=product).aggregate(
            total=Sum('stock')
        )['total'] or 0
        
        if total_stock <= 0:
            messages.error(request, f'{product.name} is out of stock!')
            return redirect('shop_product_detail', pk=product.id)
        
        # Options (size / extras): link mein ?o=2,5 ki tarah aate hain; server par jaanch hoti hai
        chosen, extras, opt_error = resolve_selection(
            product, cart_options.parse_option_ids(request.GET.get('o')))
        if opt_error:
            messages.error(request, opt_error)
            return redirect('shop_product_detail', pk=product.id)

        final_price = Decimal(str(get_product_final_price(product))) + extras
        note = cart_options.clean_note(request.GET.get('n'))
        line_key = cart_options.make_cart_key(product_id, [o.id for o in chosen], note)
        
        request.session['cart'] = {
            line_key: {
                'product_id': product.id,
                'name': product.name,
                'price': float(final_price),
                'quantity': 1,
                'image': product.image.url if product.image else None,
                'vendor_id': product.vendor_id or 0,
                'cart_key': line_key,
                'option_ids': [o.id for o in chosen],
                'options_text': cart_options.options_text(chosen),
                'options_extra': float(extras),
                'note': note,
            }
        }
        
        request.session['buy_now_mode'] = True
        request.session['buy_now_product_id'] = product.id
        request.session.modified = True
        request.session.save()
        try:                                   # B: shop traffic analytics
            from ..shop_traffic import log_cart_add
            log_cart_add(request, product, 1, unit_price=final_price)
        except Exception:
            logger.exception('shop_traffic buy_now')
        
        if request.user.is_authenticated and hasattr(request.user, 'customer_profile'):
            return redirect('checkout')
        else:
            return redirect(f'/shop/login/?next=/shop/checkout/')
    
    except Exception as e:
        logger.error(f"Buy Now error: {e}")
        messages.error(request, 'Something went wrong. Please try again.')
        return redirect('shop_home')






@require_POST
def add_to_cart(request):
    """Add product to cart"""
    try:
        data = json.loads(request.body) if request.body else request.POST
        
        if request.session.get('buy_now_mode'):
            del request.session['buy_now_mode']
        if request.session.get('buy_now_product_id'):
            del request.session['buy_now_product_id']
        
        try:
            product_id = int(data.get('product_id'))
        except (ValueError, TypeError):
            return JsonResponse({'success': False, 'message': 'Invalid product'})
        
        try:
            quantity = int(data.get('quantity', 1))
        except (ValueError, TypeError):
            quantity = 1
        
        if quantity < 1:
            return JsonResponse({'success': False, 'message': 'Quantity must be at least 1'})
        
        if quantity > 1000:
            return JsonResponse({'success': False, 'message': 'Quantity is too high (max 1000)'})
        
        product = get_object_or_404(Product, id=product_id, is_active=True)

        closed_msg = store_closed_message(product)
        if closed_msg:
            return JsonResponse({'success': False, 'message': closed_msg})

        total_stock = Inventory.objects.filter(product=product).aggregate(
            total=Sum('stock')
        )['total'] or 0
        
        if total_stock <= 0:
            return JsonResponse({'success': False, 'message': 'This product is out of stock'})
        
        # Options (size / extras): server par jaanch + price (customer ki bheji price par bharosa nahi)
        option_ids = cart_options.parse_option_ids(data.get('options'))
        chosen, extras, opt_error = resolve_selection(product, option_ids)
        if opt_error:
            return JsonResponse({
                'success': False,
                'needs_options': True,
                'product_url': reverse('shop_product_detail', args=[product.id]),
                'message': opt_error,
            })

        final_price = Decimal(str(get_product_final_price(product))) + extras
        
        cart = request.session.get('cart', {})
        note = cart_options.clean_note(data.get('note'))
        product_key = cart_options.make_cart_key(product_id, [o.id for o in chosen], note)

        # ✅ Ek waqt mein ek hi store: doosre store ka maal aaye to poochho
        new_store = product.vendor_id or 0
        current_store = store_orders.cart_store_id(cart)
        if cart and current_store is not None and current_store != new_store:
            replace = str(data.get('replace_cart', '')).lower() in ('1', 'true', 'yes')
            if not replace:
                return JsonResponse({
                    'success': False,
                    'cart_conflict': True,
                    'current_store': store_orders.store_name(current_store),
                    'new_store': store_orders.store_name(new_store),
                    'message': (f'Aap ke cart mein "{store_orders.store_name(current_store)}" ka maal hai. '
                                f'Purana cart khali karun?'),
                })
            cart = {}

        # Stock: is product ki saari lines (alag options) milakar
        already = cart_options.units_in_cart(cart, product.id)
        if already + quantity > total_stock:
            return JsonResponse({
                'success': False,
                'message': f'Only {int(total_stock)} units are available' if shop_flag('shop_show_stock_count') else 'This quantity is not available'
            })

        if product_key in cart:
            cart[product_key]['quantity'] += quantity
            cart[product_key]['price'] = float(final_price)
        else:
            cart[product_key] = {
                'product_id': product.id,
                'name': product.name,
                'price': float(final_price),
                'quantity': quantity,
                'image': product.image.url if product.image else None,
                'vendor_id': new_store,
                'cart_key': product_key,
                'option_ids': [o.id for o in chosen],
                'options_text': cart_options.options_text(chosen),
                'options_extra': float(extras),
                'note': note,
            }
        
        request.session['cart'] = cart
        request.session.modified = True
        
        cart_count = sum(item['quantity'] for item in cart.values())
        try:                                   # B: shop traffic analytics
            from ..shop_traffic import log_cart_add
            log_cart_add(request, product, quantity, unit_price=final_price)
        except Exception:
            logger.exception('shop_traffic cart add')
        
        return JsonResponse({
            'success': True,
            'message': f'{product.name} was added to the cart!',
            'cart_count': cart_count,
        })
    except Exception as e:
        logger.error(f"Add to cart error: {e}")
        return JsonResponse({'success': False, 'message': 'Something went wrong'})






def cart_view(request):
    """Cart page — with delivery options and free progress"""
    
    cart = request.session.get('cart', {})
    
    if not cart:
        company = CompanyInfo.objects.first()
        context = {
            'company_name': company.name if company else 'Shop',
            'company': company,
            'cart_items': [],
            'subtotal': Decimal('0.00'),
            'delivery_charges': Decimal('0.00'),
            'total_amount': Decimal('0.00'),
            'cart_count': 0,
            'delivery_info': None,
            'delivery_options': [],
            'free_delivery_progress': None,
            'store': None,
        }
        return render(request, 'customer_portal/cart.html', context)
    
    # ✅ Get customer for city-based pricing
    customer = None
    if request.user.is_authenticated and hasattr(request.user, 'customer_profile'):
        customer = request.user.customer_profile.customer
    
    # ✅ Get selected delivery type from session
    delivery_type = request.session.get('delivery_type', 'standard')
    
    # ✅ Calculate with delivery system
    data = calculate_cart_data(cart, customer=customer, delivery_type=delivery_type)

    # Coupon / Pro delivery / wallet ke baad asal total (guest ke liye wallet nahi)
    offer = offers.prepare(cart, data, customer, request.session)
    
    company = CompanyInfo.objects.first()
    
    context = {
        'company_name': company.name if company else 'Shop',
        'company': company,
        'cart_items': data['cart_items'],
        'subtotal': data['subtotal'],
        'delivery_charges': offer['delivery'],
        'total_amount': offer['total'],
        'delivery_info': data['delivery_info'],
        'delivery_options': data['delivery_options'],
        'free_delivery_progress': data['free_delivery_progress'],
        'store': data['store'],
        'selected_delivery': delivery_type,
        'cart_count': get_cart_count_value(request),
        'offer': offer,
        'coupons_on': shop_flag('shop_coupons_enabled'),
        'gst': tax.cart_gst(data['cart_items'], offer.get('discount', 0)),
        'show_sub': substitution.cart_is_mart(cart),
        'sub_pref': substitution.current(request.session),
        'sub_choices': substitution.CHOICES,
    }
    return render(request, 'customer_portal/cart.html', context)






@require_POST
def update_cart(request):
    """Update cart item quantity"""
    try:
        data = json.loads(request.body)
        
        cart = request.session.get('cart', {})
        # Naya cart: cart_key (options ke sath alag line). Purana page: sirf product_id.
        product_key = str(data.get('cart_key') or data.get('product_id') or '')
        line = cart.get(product_key)
        if line:
            try:
                product_id = int(line.get('product_id'))
            except (ValueError, TypeError):
                return JsonResponse({'success': False, 'message': 'Invalid product'})
        else:
            try:
                product_id = int(str(product_key).split(':')[0])
            except (ValueError, TypeError):
                return JsonResponse({'success': False, 'message': 'Invalid product'})
        
        try:
            quantity = int(data.get('quantity', 1))
        except (ValueError, TypeError):
            return JsonResponse({'success': False, 'message': 'Invalid quantity'})
        
        if quantity > 0:
            product = Product.objects.filter(id=product_id).first()
            if product:
                total_stock = Inventory.objects.filter(product=product).aggregate(
                    total=Sum('stock')
                )['total'] or 0
                
                # Is product ki doosri option lines ki qty bhi ginein
                others = cart_options.units_in_cart(cart, product_id) - (
                    int(line.get('quantity', 0)) if line else 0)
                if quantity + others > total_stock:
                    return JsonResponse({
                        'success': False,
                        'message': f'Only {int(total_stock)} units are available' if shop_flag('shop_show_stock_count') else 'This quantity is not available'
                    })
        
        if product_key in cart:
            if quantity > 0:
                cart[product_key]['quantity'] = quantity
            else:
                del cart[product_key]
            
            request.session['cart'] = cart
            request.session.modified = True
        
        # ✅ Recalculate
        customer = None
        if request.user.is_authenticated and hasattr(request.user, 'customer_profile'):
            customer = request.user.customer_profile.customer
        
        delivery_type = request.session.get('delivery_type', 'standard')
        data = calculate_cart_data(cart, customer=customer, delivery_type=delivery_type)
        
        return JsonResponse({
            'success': True,
            'subtotal': float(data['subtotal']),
            'delivery': float(data['delivery_charges']),
            'total': float(data['total_amount']),
            'store_min': {
                'min_order': float(data['store']['min_order']),
                'min_ok': data['store']['min_ok'],
                'short_by': float(data['store']['short_by']),
            } if data.get('store') and data['store']['is_vendor_store'] else None,
            'free_progress': {
                'percent': data['free_delivery_progress']['percent'] if data['free_delivery_progress'] else 0,
                'remaining': float(data['free_delivery_progress']['remaining']) if data['free_delivery_progress'] else 0,
                'unlocked': data['free_delivery_progress']['unlocked'] if data['free_delivery_progress'] else False,
            } if data['free_delivery_progress'] else None,
        })
    except Exception as e:
        logger.error(f"Update cart error: {e}")
        return JsonResponse({'success': False, 'message': 'Error'})






@require_POST
def remove_from_cart(request, product_id):
    """Remove item from cart"""
    try:
        # product_id yahan cart ki key hai: '12' ya options ke sath '12:3-7'
        product_key = str(product_id)
        if not cart_options.is_valid_cart_key(product_key):
            return JsonResponse({'success': False, 'message': 'Invalid product'})
        
        cart = request.session.get('cart', {})
        
        if product_key in cart:
            del cart[product_key]
            request.session['cart'] = cart
            request.session.modified = True
        
        return JsonResponse({'success': True})
    except Exception as e:
        logger.error(f"Remove from cart error: {e}")
        return JsonResponse({'success': False, 'message': 'Error'})






@require_POST
def set_delivery_type(request):
    """AJAX: Customer delivery type change kare"""
    try:
        data = json.loads(request.body)
        delivery_type = data.get('delivery_type', 'standard')
        
        valid_types = ['standard', 'express', 'pickup']
        if delivery_type not in valid_types:
            delivery_type = 'standard'
        
        request.session['delivery_type'] = delivery_type
        request.session.modified = True
        
        # ✅ Recalculate
        cart = request.session.get('cart', {})
        customer = None
        if request.user.is_authenticated and hasattr(request.user, 'customer_profile'):
            customer = request.user.customer_profile.customer
        
        data_result = calculate_cart_data(cart, customer=customer, delivery_type=delivery_type)
        
        return JsonResponse({
            'success': True,
            'delivery_charges': float(data_result['delivery_charges']),
            'total_amount': float(data_result['total_amount']),
            'delivery_info': {
                'message': data_result['delivery_info']['message'],
                'time': data_result['delivery_info']['time_estimate'],
                'is_free': data_result['delivery_info']['is_free'],
            },
        })
    except Exception as e:
        logger.error(f"Set delivery type error: {e}")
        return JsonResponse({'success': False, 'message': safe_error(e)})
