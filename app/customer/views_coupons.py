"""Customer side: coupon lagana / hatana (cart aur checkout page se)."""
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from ..shop_flags import flag_required
from . import coupons as coupon_logic
from . import store_orders
from ..models import Coupon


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
# Merge (Prfinal B -> A): API checkout ke liye rate limit.
# B ke asal `_throttled` ka source is zip mein nahi tha; yeh test (tests_customer_checkout.test_throttle:
# 10 galat koshishon ke baad 11vin par 429) ke mutabiq likha gaya hai. Coupon faisle ke waqt B se milayein.
# ---------------------------------------------------------------------------
COUPON_TRY_LIMIT = 10          # itni koshishon tak ijazat
COUPON_TRY_WINDOW = 10 * 60    # seconds


def _throttled(user_id):
    """True agar is user ne pichhle 10 minute mein coupon lagane ki 10 se zyada koshishein kar li hon."""
    from django.core.cache import cache
    key = f'coupon_try:{user_id}'
    if cache.add(key, 1, COUPON_TRY_WINDOW):
        return False
    try:
        n = cache.incr(key)
    except ValueError:             # key abhi expire ho gayi
        cache.set(key, 1, COUPON_TRY_WINDOW)
        return False
    return n > COUPON_TRY_LIMIT


# ---------------------------------------------------------------- vendor app API ki validation
MAX_VENDOR_COUPONS = 50
MAX_PERCENT_VENDOR = Decimal('70')
MAX_FIXED = Decimal('100000')
CODE_RE = re.compile(r'^[A-Z0-9]{3,20}$')


def _num(raw, label, errors, lo, hi, default=None):
    raw = (raw or '').strip()
    if raw == '':
        return default
    try:
        val = Decimal(raw)
    except InvalidOperation:
        errors.append(f'{label}: sahi number likhein')
        return default
    if not val.is_finite():
        errors.append(f'{label}: sahi number likhein')
        return default
    if val < lo or val > hi:
        errors.append(f'{label}: {lo} se {hi} ke beech hona chahiye')
        return default
    return val


def _date(raw, label, errors):
    raw = (raw or '').strip()
    if not raw:
        return None
    try:
        d = datetime.strptime(raw, '%Y-%m-%d').date()
    except ValueError:
        errors.append(f'{label}: tareekh sahi nahi')
        return None
    return d


def _clean_vendor_coupon(post, exclude_pk=None):
    """Web form aur vendor app API dono yahi validation use karte hain.
    exclude_pk: edit karte waqt us coupon ka apna pk (taake apna code 'pehle se maujood' na ginay)."""
    errors = []
    code = ''.join((post.get('code') or '').split()).upper()
    same_code = Coupon.objects.filter(code=code)
    if exclude_pk is not None:
        same_code = same_code.exclude(pk=exclude_pk)
    if not CODE_RE.match(code):
        errors.append('Code 3 se 20 harf/number ka ho (jaise WELCOME50), koi space ya nishan nahi')
    elif same_code.exists():
        errors.append('Yeh code pehle se kisi aur coupon ka hai, doosra code chunein')

    dtype = post.get('discount_type')
    if dtype not in (Coupon.TYPE_PERCENT, Coupon.TYPE_FIXED):
        errors.append('Percent ya fixed chunein (free delivery coupon abhi nahi)')
        dtype = Coupon.TYPE_PERCENT

    value = Decimal('0')
    max_discount = None
    if dtype == Coupon.TYPE_PERCENT:
        value = _num(post.get('value'), 'Percent', errors, Decimal('1'), MAX_PERCENT_VENDOR, Decimal('0'))
        max_discount = _num(post.get('max_discount'), 'Max discount', errors, Decimal('1'), MAX_FIXED)
    elif dtype == Coupon.TYPE_FIXED:
        value = _num(post.get('value'), 'Rs. discount', errors, Decimal('1'), MAX_FIXED, Decimal('0'))
    if not value and not errors:
        errors.append('Discount ki miqdar likhein')

    usage = _num(post.get('usage_limit'), 'Kul istemal', errors, Decimal('1'), Decimal('100000'))
    per_c = _num(post.get('per_customer_limit'), 'Har customer', errors, Decimal('0'), Decimal('100'), Decimal('1'))
    valid_from = _date(post.get('valid_from'), 'Shuru ki tareekh', errors)
    valid_until = _date(post.get('valid_until'), 'Khatam ki tareekh', errors)
    if valid_from and valid_until and valid_until < valid_from:
        errors.append('Khatam ki tareekh shuru se pehle nahi ho sakti')

    data = {
        'code': code,
        'title': (post.get('title') or '').strip()[:80],
        'discount_type': dtype,
        'value': value or Decimal('0'),
        'max_discount': max_discount,
        'min_order': _num(post.get('min_order'), 'Minimum order', errors, Decimal('0'), Decimal('1000000'), Decimal('0')),
        'usage_limit': int(usage) if usage else None,
        'per_customer_limit': int(per_c if per_c is not None else 1),
        'first_order_only': post.get('first_order_only') == 'on',
        'starts_on': valid_from,
        'ends_on': valid_until,
    }
    return data, errors
