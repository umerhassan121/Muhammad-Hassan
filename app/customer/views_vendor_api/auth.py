"""auth - part of views_vendor_api (split from the old single file; logic unchanged)."""

from axes.utils import reset as axes_reset
from django.contrib.auth import authenticate
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from django.utils.timezone import now
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from ...models import VendorProfile, VendorPushToken, VendorStaff
from ...shop_flags import shop_flag
from ..vendor_access import role_can_open
from ..vendor_nav import NAV_GROUPS
from ..views_customer_auth import get_client_ip, normalize_phone
from ..views_vendor_portal import LOGIN_LOCK_SECONDS, LOGIN_MAX_ATTEMPTS, _login_key

from .core import PENDING_MSG, _data, _err, _make_staff_token, _make_token, _no_store, _rate_hit, _vendor_json, vendor_api


@csrf_exempt
@require_http_methods(['POST'])
@_no_store
def api_login(request):
    d = _data(request)
    phone_raw = str(d.get('phone') or '').strip()[:20]
    password = d.get('password') or ''
    if not phone_raw or not password or not isinstance(password, str):
        return _err('Enter both phone and password')

    ip = get_client_ip(request) or ''
    if _rate_hit(f'vendor_login_ip:{ip}', getattr(settings, 'VENDOR_LOGIN_IP_LIMIT', 0),
                 int(getattr(settings, 'VENDOR_LOGIN_IP_WINDOW', 300) or 300)):
        return _err('Too many attempts. Please try again after a while.', 429, code='locked')
    phone = normalize_phone(phone_raw)
    key = _login_key(phone, ip)      # web login wala hi lockout
    if cache.get(key, 0) >= LOGIN_MAX_ATTEMPTS:
        return _err('Too many attempts. Please try again in 10 minutes.', 429, code='locked')

    profile = (VendorProfile.objects.select_related('user', 'vendor')
               .filter(vendor__contact_number=phone).first())
    rec = None
    if profile is None:
        rec = VendorStaff.objects.select_related('user', 'store__user', 'store__vendor').filter(phone=phone, is_active=True).first()
        if rec and rec.store.user and not (rec.user.is_staff or rec.user.is_superuser):
            if authenticate(request, username=rec.user.username, password=password):
                cache.delete(key)
                axes_reset(username=rec.user.username)
                store = rec.store
                out = {'ok': True, 'token': _make_staff_token(rec), 'vendor': _vendor_json(store)}
                if not store.is_approved:
                    out['message'] = PENDING_MSG
                return JsonResponse(out)
    user = None
    if profile and profile.user and not (profile.user.is_staff or profile.user.is_superuser):
        user = authenticate(request, username=profile.user.username, password=password)
    if not user:
        cache.set(key, cache.get(key, 0) + 1, LOGIN_LOCK_SECONDS)
        return _err('Incorrect phone or password', 401, code='bad_login')

    cache.delete(key)
    # sahi password: pichli ghaltiyan na jurti rahein (token login, session nahi)
    axes_reset(username=profile.user.username)
    profile.last_login_at = now()
    profile.save(update_fields=['last_login_at'])
    out = {'ok': True, 'token': _make_token(profile), 'vendor': _vendor_json(profile)}
    if not profile.is_approved:
        out['message'] = PENDING_MSG          # token milta hai taake app 'approval baqi' screen dikha sake
    return JsonResponse(out)


@vendor_api(['POST'], approval_required=False)
def api_logout(request, profile):
    """Token stateless hai (app apna token mita deti hai). Is phone ka push token server se bhi hat jata hai,
    taake logout ke baad is phone par vendor ke alert na aayein."""
    d = _data(request)
    tok = str(d.get('push_token') or d.get('token') or '').strip()
    if tok:
        VendorPushToken.objects.filter(profile=profile, token=tok).delete()
    return JsonResponse({'ok': True})


MAX_PUSH_TOKENS = 5     # ek vendor ke zyada se zyada itne phone


@vendor_api(['POST'])
def api_push_token(request, profile):
    """App apna FCM token yahan register karti hai (login ke baad aur token badalne par).

    Body: {token, platform?, device?}. Token ek hi vendor ka hota hai: kisi aur vendor ne isi phone par
    login kiya to token naye vendor ka ho jata hai (purane vendor ko is phone par alert nahi jayega).
    """
    d = _data(request)
    token = str(d.get('token') or '').strip()
    if not (20 <= len(token) <= 255) or any(c.isspace() for c in token):
        return _err('Invalid push token.')
    platform = (str(d.get('platform') or 'android').strip() or 'android')[:20]
    defaults = {'profile': profile, 'platform': platform, 'staff': request.vendor_staff}
    device = str(d.get('device') or '').strip()[:100]
    if device:
        defaults['device'] = device
    with transaction.atomic():
        VendorPushToken.objects.update_or_create(token=token, defaults=defaults)
        keep = list(VendorPushToken.objects.filter(profile=profile, staff=request.vendor_staff).order_by('-updated_at', '-pk')
                    .values_list('pk', flat=True)[:MAX_PUSH_TOKENS])
        VendorPushToken.objects.filter(profile=profile, staff=request.vendor_staff).exclude(pk__in=keep).delete()
    return JsonResponse({'ok': True})


@vendor_api(['GET'], approval_required=False)
def api_me(request, profile):
    role = request.vendor_role
    hidden = [i['url_name'] for g in NAV_GROUPS for i in g['items']
              if (i.get('flag') and not shop_flag(i['flag'])) or not role_can_open(role, i['url_name'])]
    if role != 'owner':
        hidden += ['vendor_settings', 'vendor_payouts', 'vendor_statements', 'vendor_documents',
                   'vendor_purchases', 'vendor_expenses', 'vendor_profit']
    if role == 'orders':
        hidden += ['vendor_offers', 'vendor_coupons', 'vendor_deals', 'vendor_promote', 'vendor_item_schedule',
                   'vendor_menu_quality', 'vendor_rider_cash', 'vendor_my_performance', 'vendor_reviews', 'vendor_support']
    if request.vendor_staff and request.vendor_staff.extra_stores.exists():
        hidden = [h for h in hidden if h != 'vendor_branches']
    if profile.parent_id:
        hidden.append('vendor_staff')
    out = {'ok': True, 'vendor': _vendor_json(profile), 'role': role, 'hidden': hidden}
    if not profile.is_approved:
        out['message'] = PENDING_MSG
    return JsonResponse(out)
