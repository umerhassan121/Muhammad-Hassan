"""Customer side: coupon lagana / hatana (cart aur checkout page se)."""
from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from ..shop_flags import flag_required
from . import coupons as coupon_logic
from . import store_orders


def _is_ajax(request):
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', '')


def _back(request):
    nxt = request.POST.get('next', '')
    return redirect('checkout' if nxt == 'checkout' else 'cart_view')


@require_POST
@flag_required('shop_coupons_enabled', redirect_to='cart_view')
def apply_coupon(request):
    from decimal import Decimal
    cart = request.session.get('cart', {})
    code = (request.POST.get('code') or '').strip().upper().replace(' ', '')[:30]
    customer = None
    if request.user.is_authenticated and hasattr(request.user, 'customer_profile'):
        customer = request.user.customer_profile.customer

    if not cart:
        msg, ok, discount = 'Cart khali hai.', False, Decimal('0')
    elif not code:
        msg, ok, discount = 'Coupon code likhein.', False, Decimal('0')
    else:
        from .views_customer_portal import calculate_cart_data
        subtotal = calculate_cart_data(cart, customer=customer)['subtotal']
        vendor_id = store_orders.cart_store_id(cart) or 0
        coupon, discount, err = coupon_logic.validate(code, customer, vendor_id, subtotal)
        if err:
            msg, ok = err, False
        else:
            request.session[coupon_logic.SESSION_KEY] = coupon.code
            request.session.modified = True
            msg, ok = f'{coupon.code} laag gaya. Aap ne {discount:,.2f} bachaye.', True

    if _is_ajax(request):
        return JsonResponse({'success': ok, 'message': msg, 'discount': float(discount)}, status=200 if ok else 400)
    (messages.success if ok else messages.error)(request, ('🏷️ ' if ok else '❌ ') + msg)
    return _back(request)


@require_POST
def remove_coupon(request):
    request.session.pop(coupon_logic.SESSION_KEY, None)
    request.session.modified = True
    if _is_ajax(request):
        return JsonResponse({'success': True})
    messages.info(request, 'Coupon removed.')
    return _back(request)


# ---------------------------------------------------------------------------
# Helpers for the JSON API (customer checkout / vendor app), adapted to A's Coupon model.
# ---------------------------------------------------------------------------
MAX_VENDOR_COUPONS = 50
MAX_VENDOR_PERCENT = Decimal('70')
_API_TYPES = ('percent', 'fixed')       # B ka 'free_delivery' A ke model mein nahi


def _throttled(key, limit=10, window=600):
    """True = koshish ki hadd (10 / 10 minute) paar. key = user id."""
    k = f'coupon_try:{key}'
    cache.add(k, 0, window)
    try:
        n = cache.incr(k)
    except ValueError:
        cache.set(k, 1, window)
        n = 1
    return n > limit


def _dec(raw, errors, label, required=False, minimum=None):
    raw = (raw or '').strip()
    if not raw:
        if required:
            errors.append(f'{label} likhein')
        return None
    try:
        v = Decimal(raw)
    except InvalidOperation:
        errors.append(f'{label} theek nahi')
        return None
    if minimum is not None and v < minimum:
        errors.append(f'{label} {minimum} se kam nahi ho sakta')
    return v


def _int(raw, errors, label, default=None):
    raw = (raw or '').strip()
    if raw == '':
        return default
    if not raw.isdigit():
        errors.append(f'{label} poora number hona chahiye')
        return default
    return int(raw)


def _ymd(raw, errors, label):
    raw = (raw or '').strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        errors.append(f'{label} ki tareekh theek nahi (YYYY-MM-DD)')
        return None


def _clean_vendor_coupon(form, exclude_pk=None):
    """Vendor ke coupon form (sab text) ko Coupon fields mein badlo -> (data, errors).
    data keys A ke model ke hain (starts_on / ends_on). Form ke valid_from / valid_until = tareekh."""
    from django.utils import timezone
    from ..models import Coupon
    errors = []
    code = (form.get('code') or '').strip().upper().replace(' ', '')
    if not code or len(code) > 30 or not code.replace('-', '').replace('_', '').isalnum():
        errors.append('Code 1-30 akshar ka ho (harf, number, - _)')
    elif Coupon.objects.filter(code=code).exclude(pk=exclude_pk).exists():
        errors.append('Yeh code pehle se maujood hai, doosra code chunein')
    dtype = (form.get('discount_type') or '').strip()
    if dtype not in _API_TYPES:
        errors.append('Discount type percent ya fixed hona chahiye')
    value = _dec(form.get('value'), errors, 'Value', required=True, minimum=Decimal('0.01'))
    if value is not None and dtype == 'percent' and value > MAX_VENDOR_PERCENT:
        errors.append(f'Percent {MAX_VENDOR_PERCENT} se zyada nahi ho sakta')
    max_discount = _dec(form.get('max_discount'), errors, 'Max discount', minimum=Decimal('0'))
    if dtype != 'percent':
        max_discount = None
    min_order = _dec(form.get('min_order'), errors, 'Min order', minimum=Decimal('0')) or Decimal('0')
    usage_limit = _int(form.get('usage_limit'), errors, 'Usage limit')
    if usage_limit is not None and usage_limit < 1:
        errors.append('Usage limit kam az kam 1')
    per_customer = _int(form.get('per_customer_limit'), errors, 'Per customer limit', default=1)
    starts_on = _ymd(form.get('valid_from'), errors, 'Shuru')
    ends_on = _ymd(form.get('valid_until'), errors, 'Khatam')
    if starts_on and ends_on and ends_on < starts_on:
        errors.append('Khatam ki tareekh shuru se pehle nahi ho sakti')
    if ends_on and exclude_pk is None and ends_on < timezone.localdate():
        errors.append('Khatam ki tareekh guzar chuki hai')
    data = {
        'code': code, 'title': (form.get('title') or '').strip()[:80], 'discount_type': dtype, 'value': value,
        'max_discount': max_discount, 'min_order': min_order, 'usage_limit': usage_limit,
        'per_customer_limit': per_customer if per_customer is not None else 1,
        'first_order_only': bool(form.get('first_order_only')), 'starts_on': starts_on, 'ends_on': ends_on,
    }
    return data, errors
