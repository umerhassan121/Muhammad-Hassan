"""core - part of views_vendor_api (split from the old single file; logic unchanged)."""

import json
import logging
import time

from functools import wraps
from django.core import signing
from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.gzip import gzip_page
from django.views.decorators.http import require_http_methods
from ...models import SaleOrder, VendorProfile, VendorStaff
from ...vendor_commission import commission_percent
from ..views_reviews import vendor_rating
from .roles import MAIN_ONLY, api_allowed

logger = logging.getLogger('app.customer.views_vendor_api')


TOKEN_SALT = 'vendor-api-v1'

TOKEN_MAX_AGE = 30 * 24 * 3600

PENDING_MSG = 'Your account is awaiting approval. Please try again once the admin approves it.'




def _data(request):
    """JSON body ya form dono chalte hain."""
    ctype = request.META.get('CONTENT_TYPE', '')
    if 'application/json' in ctype:
        try:
            d = json.loads(request.body.decode('utf-8') or '{}')
            return d if isinstance(d, dict) else {}
        except (ValueError, UnicodeDecodeError):
            return {}
    return request.POST


def _err(msg, status=400, code='error'):
    return JsonResponse({'ok': False, 'error': msg, 'message': msg, 'code': code}, status=status)


def _make_token(profile):
    return signing.dumps({'vid': profile.pk, 'pv': (profile.user.password or '')[-12:]}, salt=TOKEN_SALT)


def _make_staff_token(rec):
    return signing.dumps({'vid': rec.store_id, 'sid': rec.pk, 'pv': (rec.user.password or '')[-12:]}, salt=TOKEN_SALT)


def _store_token(store, who, extra):
    return signing.dumps({'vid': store.pk, 'pv': (who.password or '')[-12:], **extra}, salt=TOKEN_SALT)


def _profile_from_request(request):
    """Bearer token se VendorProfile; ghalat/expire/purana token ya staff user ho to None."""
    auth = request.META.get('HTTP_AUTHORIZATION', '')
    if not auth.lower().startswith('bearer '):
        return None
    try:
        payload = signing.loads(auth[7:].strip(), salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE)
    except signing.BadSignature:
        return None
    profile = (VendorProfile.objects.select_related('user', 'vendor')
               .filter(pk=payload.get('vid')).first())
    if not profile or not profile.user or not profile.user.is_active:
        return None
    if profile.user.is_staff or profile.user.is_superuser:
        return None
    request.vendor_role = 'owner'
    request.vendor_staff = None
    secret_user = profile.user
    if payload.get('sid'):
        # staff: har request par record dobara dekho (band / delete / password badalne par token foran band)
        rec = VendorStaff.objects.select_related('user').filter(pk=payload['sid'], is_active=True).first()
        if rec is None or (rec.store_id != profile.pk and not rec.extra_stores.filter(pk=profile.pk).exists()):
            return None
        if not rec.user.is_active or rec.user.is_staff or rec.user.is_superuser:
            return None
        request.vendor_role = rec.role
        request.vendor_staff = rec
        secret_user = rec.user
    elif payload.get('own'):
        # owner branch par: branch ab bhi usi ki ho, aur password owner ka dekha jata hai
        if profile.parent_id != payload['own'] or not profile.parent.user.is_active:
            return None
        secret_user = profile.parent.user
    if (secret_user.password or '')[-12:] != payload.get('pv'):
        return None          # password badal gaya -> purane token band
    return profile


def _rate_hit(key, limit, window):
    """Fixed-window counter (cache). True = hadd paar ho gayi. limit 0/None = band. Cache kharab ho to rokte nahi (API chalti rahe)."""
    if not limit:
        return False
    try:
        # Har window ki apni key: file/DB cache ka incr() expiry dobara default (300s) kar deta hai, is liye
        # purani tarah ek hi key par window kabhi khatam nahi hoti thi aur 429 ke baad bhi counter barhta rehta tha.
        window = max(int(window or 60), 1)
        bucket = f'{key}:{int(time.time() // window)}'
        cache.add(bucket, 0, window * 2)
        try:
            n = cache.incr(bucket)
        except ValueError:
            cache.set(bucket, 1, window * 2)
            n = 1
        return n > limit
    except Exception:
        logger.warning('shopkeeper api rate limit cache error', exc_info=True)
        return False


def _secure(resp):
    """Har API jawab: cache na ho (token wala data), browser type guess na kare."""
    resp['Cache-Control'] = 'no-store'
    resp['X-Content-Type-Options'] = 'nosniff'
    return resp


def vendor_api(methods, approval_required=True):
    """csrf_exempt + method check + token check (+ approval check) + rate limit + gzip (Phase V17).

    View ko (request, profile, ...) milta hai; vendor = profile.vendor.
    approval_required=False sirf login ke baad 'status dekhne' wali API (me, logout) ke liye.
    Rate limit: ek vendor ke liye `VENDOR_API_RATE_LIMIT` requests / `VENDOR_API_RATE_WINDOW` second (429 + `Retry-After`).
    """
    def deco(view):
        @csrf_exempt
        @require_http_methods(methods)
        @gzip_page
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            profile = _profile_from_request(request)
            if profile is None:
                return _secure(_err('Please log in again', 401, code='auth'))
            window = int(getattr(settings, 'VENDOR_API_RATE_WINDOW', 60) or 60)
            if _rate_hit(f'vendor_api_rl:{profile.pk}', getattr(settings, 'VENDOR_API_RATE_LIMIT', 0), window):
                resp = _err('Too many requests. Please wait a moment and try again.', 429, code='rate_limited')
                resp['Retry-After'] = str(window)
                return _secure(resp)
            if approval_required and not profile.is_approved:
                return _secure(_err(PENDING_MSG, 403, code='pending'))
            if not api_allowed(request.vendor_role, view.__name__):
                return _secure(_err('Your role does not have permission for this.', 403, code='role'))
            if profile.parent_id and request.vendor_staff is None and view.__name__ in MAIN_ONLY:
                return _secure(_err('Switch to the main store to do this.', 403, code='role'))
            return _secure(view(request, profile, *args, **kwargs))
        return wrapper
    return deco


def owned_order_or_404(profile, pk):
    """Sirf is vendor ka order; doosre vendor ka order -> Http404 (aglay phases yehi use karein)."""
    return get_object_or_404(SaleOrder, pk=pk, vendor=profile.vendor)


def _media_url(f):
    try:
        return f.url if f else None
    except ValueError:
        return None


def _vendor_json(profile):
    v = profile.vendor
    rating = vendor_rating(v)
    return {
        'id': v.pk,
        'name': profile.business_name,
        'phone': v.contact_number or '',
        'city': profile.city or '',
        'approved': bool(profile.is_approved),
        'commission_percent': float(commission_percent(profile)),
        'rating': rating['avg'],
        'rating_count': rating['count'],
        'store_status': profile.store_status,
        'is_open': bool(profile.is_open_now),
        'location_verified': bool(profile.location_verified),
        'logo': _media_url(profile.logo),
    }




def _no_store(view):
    @wraps(view)
    def wrapper(*a, **kw):
        return _secure(view(*a, **kw))
    return wrapper
