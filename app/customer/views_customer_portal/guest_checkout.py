"""Website par bina login checkout (guest). Asal order `views_guest_order.create_guest_order` banata hai (app wala hi code).

- GET  /shop/checkout/            login na ho to guest form (checkout.checkout isay bulata hai)
- POST /shop/place-guest-order/   session cart se items -> create_guest_order (CSRF lagi hai)
OTP: page ka JS /api/customer/guest/otp/send|verify/ ko bulata hai, `otp_token` form mein jata hai.
Logged-in customer ka flow (checkout._checkout_member / place_order) is file se chhua nahi jata.
"""
import logging
import secrets

from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from ...models import CompanyInfo
from ...shop_flags import flag_required
from .. import store_orders
from .helpers import calculate_cart_data, get_empty_customer

logger = logging.getLogger('app.customer.views_customer_portal')

SESSION_KEY_FORM = 'guest_idem_key'          # ek koshish ke liye ek hi idempotency key (refresh / double click se bachao)


def guest_checkout_enabled():
    return bool(getattr(settings, 'GUEST_ORDER_ENABLED', True))


def _cart_items(cart):
    """Session cart -> create_guest_order ki items list."""
    out = []
    for item in (cart or {}).values():
        if not isinstance(item, dict):
            continue
        out.append({'product_id': item.get('product_id'), 'quantity': item.get('quantity', 1),
                    'option_ids': item.get('option_ids') or [], 'note': item.get('note') or ''})
    return out


def _idem_key(request, fresh=False):
    key = request.session.get(SESSION_KEY_FORM)
    if fresh or not key:
        key = 'web' + secrets.token_hex(14)
        request.session[SESSION_KEY_FORM] = key
    return key


def _context(request, form=None, error='', error_code=''):
    from .. import views_guest_order as guest
    cart = request.session.get('cart', {})
    delivery_type = request.session.get('delivery_type', 'standard')
    data = calculate_cart_data(cart, customer=get_empty_customer(), delivery_type=delivery_type)
    company = CompanyInfo.objects.first()
    return {
        'company_name': company.name if company else 'Shop',
        'company': company,
        'cart_items': data['cart_items'],
        'subtotal': data['subtotal'],
        'delivery_charges': data['delivery_charges'],
        'total_amount': data['subtotal'] + data['delivery_charges'],
        'delivery_options': data['delivery_options'],
        'selected_delivery': (form or {}).get('delivery_type') or delivery_type,
        'cart_count': sum(i.get('quantity', 0) for i in cart.values()),
        'idempotency_key': _idem_key(request),
        'otp_on': guest._otp_active(),
        'otp_required': error_code == 'otp_required',
        'form': form or {},
        'error': error,
        'error_code': error_code,
        'page_title': 'Checkout',
    }


def guest_checkout_page(request, form=None, error='', error_code='', status=200):
    cart = request.session.get('cart', {})
    if not cart:
        messages.warning(request, 'Cart is empty!')
        return redirect('shop_home')
    return render(request, 'customer_portal/guest_checkout.html', _context(request, form, error, error_code),
                  status=status)


@flag_required('shop_ordering_enabled')
@require_POST
def place_guest_order(request):
    from .. import views_guest_order as guest
    if request.user.is_authenticated:                    # login customer ka apna raasta hai
        return redirect('checkout')
    if not guest_checkout_enabled():
        messages.error(request, 'Ordering without an account is not available right now. Please log in.')
        return redirect('checkout')
    cart = request.session.get('cart', {})
    if not cart:
        messages.warning(request, 'Cart is empty!')
        return redirect('shop_home')

    p = request.POST
    form = {k: (p.get(k) or '').strip() for k in ('name', 'phone', 'address', 'delivery_type', 'lat', 'lng')}
    ok, payload, status = guest.create_guest_order(
        request, form['name'], form['phone'], form['address'], _cart_items(cart),
        delivery_type=form['delivery_type'] or request.session.get('delivery_type', 'standard'),
        lat=form['lat'] or None, lng=form['lng'] or None,
        idempotency_key=(p.get('idempotency_key') or '').strip(),
        otp_token=(p.get('otp_token') or '').strip(),
        scheduled_for=request.session.get(store_orders.SCHEDULE_SESSION_KEY) or '')
    if not ok:
        code = payload.get('code', 'error')
        if code in ('key_used',):                         # purani key: nayi key ke saath dobara
            _idem_key(request, fresh=True)
        return guest_checkout_page(request, form, payload.get('message') or 'Could not place the order.', code,
                                   status=200)

    # Kamyabi: cart / session saaf (login wale place_order jaisa), phir success page
    for k in ('buy_now_mode', 'buy_now_product_id', 'delivery_type', 'scheduled_for', SESSION_KEY_FORM):
        request.session.pop(k, None)
    request.session['cart'] = {}
    request.session.modified = True
    company = CompanyInfo.objects.first()
    o = payload.get('order') or {}
    return render(request, 'customer_portal/guest_order_success.html', {
        'company_name': company.name if company else 'Shop', 'company': company,
        'order': o, 'tracking_url': payload.get('tracking_url', ''),
        'confirmation_call': bool(payload.get('confirmation_call')),
        'duplicate': bool(payload.get('duplicate')), 'cart_count': 0, 'page_title': 'Order received',
    })
