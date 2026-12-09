"""profile - part of views_vendor_api (split from the old single file; logic unchanged)."""

import logging

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from django.urls import reverse
from ...models import CompanyInfo, SaleOrder, VendorProfile, VendorPushToken
from ...vendor_commission import commission_percent
from ..views_account_deletion import (
    LOCK_SECONDS as DELETE_LOCK_SECONDS, MAX_PASSWORD_TRIES as DELETE_MAX_TRIES,
    vendor_has_active_orders, wipe_vendor_account,
)
from ..whatsapp_link import build_whatsapp_link
from ..views_vendor_portal import LOGIN_LOCK_SECONDS, LOGIN_MAX_ATTEMPTS

from .core import _data, _err, _make_token, _media_url, _vendor_json, vendor_api
from .order_detail import _iso
from .products import _validation_err
from .store import PROFILE_NAME_MAX, PROFILE_NAME_MIN, _store_text

logger = logging.getLogger('app.customer.views_vendor_api')


PROFILE_CITY_MAX = 100

PROFILE_ADDRESS_MIN, PROFILE_ADDRESS_MAX = 10, 500

PROFILE_EMAIL_MAX = 100

PASSWORD_MIN, PASSWORD_MAX = 6, 128


def _owner_name(user):
    return ' '.join(p for p in (user.first_name, user.last_name) if p).strip()


def _open_orders_count(vendor):
    from ..views_account_deletion import ACTIVE_ORDER_STATUSES
    return SaleOrder.objects.filter(vendor=vendor, status__in=ACTIVE_ORDER_STATUSES).count()


def _support_json(request, profile):
    """Madad: company ka phone / email, WhatsApp link, privacy policy + account delete ke public pages."""
    company = None
    try:
        company = CompanyInfo.objects.first()
    except Exception:
        company = None
    text = (f"Assalam o Alaikum! Main {profile.business_name} ka vendor hoon "
            f"(phone {profile.vendor.contact_number or ''}). Mujhe madad chahiye.")
    try:
        wa = build_whatsapp_link(company, text) if company else ''
    except Exception:
        wa = ''
    return {
        'name': (getattr(company, 'name', '') or '') if company else '',
        'phone': (getattr(company, 'contact_number', '') or '') if company else '',
        'email': (getattr(company, 'email', '') or '') if company else '',
        'whatsapp_url': wa,
        'privacy_url': request.build_absolute_uri(reverse('privacy_policy')),
        'delete_url': request.build_absolute_uri(reverse('delete_account_info')),
    }


def _profile_full_json(request, profile):
    user, v = profile.user, profile.vendor
    open_orders = _open_orders_count(v)
    return {
        'store_name': profile.business_name,
        'owner_name': _owner_name(user),
        'phone': v.contact_number or '',          # login ID hai - yahan se badalta nahi
        'email': user.email or '',
        'city': profile.city or '',
        'address': v.address or '',
        'approved': bool(profile.is_approved),
        'commission_percent': float(commission_percent(profile)),
        'joined': _iso(profile.created_at),
        'last_login': _iso(profile.last_login_at),
        'logo': _media_url(profile.logo),
        'open_orders': open_orders,
        'can_delete': open_orders == 0,
    }


def _profile_response(request, profile, message=''):
    out = {'ok': True, 'profile': _profile_full_json(request, profile), 'vendor': _vendor_json(profile),
           'support': _support_json(request, profile)}
    if message:
        out['message'] = message
    return JsonResponse(out)


@vendor_api(['GET', 'POST'])
def api_profile(request, profile):
    """GET/POST /api/vendor/profile/

    GET : profile + madad (support phone / WhatsApp / privacy policy / account delete page).
    POST: owner_name, email, city, address mein se jo bheje wohi badalta hai (baqi waise hi). Phone login ID hai aur store ka
          naam hisaab ke records se juda hai - dono yahan se nahi badalte. Ghalti par 400 `errors` ki list ke saath, kuch save nahi hota.
    """
    if request.method == 'GET':
        return _profile_response(request, profile)

    d = _data(request)
    errors = []
    new = {}

    if 'owner_name' in d:
        name = _store_text(d.get('owner_name'))
        name = ' '.join((name or '').split())
        if len(name) < PROFILE_NAME_MIN:
            errors.append(f'Apna poora naam likhein (kam az kam {PROFILE_NAME_MIN} harf).')
        elif len(name) > PROFILE_NAME_MAX:
            errors.append(f'Naam zyada se zyada {PROFILE_NAME_MAX} harf ka ho sakta hai.')
        else:
            new['owner_name'] = name
    if 'email' in d:
        email = (_store_text(d.get('email')) or '').strip()
        try:
            if not email or len(email) > PROFILE_EMAIL_MAX:
                raise ValidationError('x')
            validate_email(email)
        except ValidationError:
            errors.append('Sahi email address likhein.')
        else:
            if User.objects.filter(email__iexact=email).exclude(pk=profile.user_id).exists():
                errors.append('Ye email pehle se kisi aur account par hai.')
            else:
                new['email'] = email
    if 'city' in d:
        city = ' '.join((_store_text(d.get('city')) or '').split())
        if not city:
            errors.append('City likhein.')
        elif len(city) > PROFILE_CITY_MAX:
            errors.append(f'City zyada se zyada {PROFILE_CITY_MAX} harf ki ho sakti hai.')
        else:
            new['city'] = city
    if 'address' in d:
        address = (_store_text(d.get('address')) or '').strip()
        if len(address) < PROFILE_ADDRESS_MIN:
            errors.append(f'Poora address likhein (kam az kam {PROFILE_ADDRESS_MIN} harf).')
        elif len(address) > PROFILE_ADDRESS_MAX:
            errors.append(f'Address zyada se zyada {PROFILE_ADDRESS_MAX} harf ka ho sakta hai.')
        else:
            new['address'] = address
    if errors:
        return _validation_err(errors)
    if not new:
        return _err('Kuch badalne ko nahi diya (naam, email, city ya address).')

    with transaction.atomic():
        locked = (VendorProfile.objects.select_for_update()
                  .select_related('user', 'vendor').get(pk=profile.pk))
        user, vendor = locked.user, locked.vendor
        if 'owner_name' in new:
            parts = new['owner_name'].split()
            user.first_name, user.last_name = parts[0][:150], ' '.join(parts[1:])[:150]
        if 'email' in new:
            user.email = new['email']
        if 'owner_name' in new or 'email' in new:
            user.save(update_fields=[f for f, k in (('first_name', 'owner_name'), ('last_name', 'owner_name'),
                                                    ('email', 'email')) if k in new])
        if 'city' in new:
            locked.city = new['city']
            locked.save(update_fields=['city'])
        if 'address' in new:
            vendor.address = new['address']
            vendor.save(update_fields=['address'])
    return _profile_response(request, locked, 'Profile update ho gaya.')


@vendor_api(['POST'])
def api_password(request, profile):
    """POST /api/vendor/password/   body: {old_password, new_password, push_token?}

    Naya token wapis milta hai (is phone ke liye). Token mein password ka hissa hota hai, is liye doosre phone ke purane
    token khud band ho jate hain (unka agla call 401 -> login screen). Un phones ke push token bhi server se hat jate hain
    (logout hue phone par alert na aaye); is phone ka `push_token` bheja ho to wo rehta hai.
    Lockout: 5 galat purane password -> 10 minute (web login jaisa).
    """
    d = _data(request)
    old, new = d.get('old_password') or '', d.get('new_password') or ''
    if not old or not new or not isinstance(old, str) or not isinstance(new, str):
        return _err('Purana aur naya password dono likhein.')
    key = f'vendor_api_pw:{profile.pk}'
    if cache.get(key, 0) >= LOGIN_MAX_ATTEMPTS:
        return _err('Bohat zyada koshishen. 10 minute baad dobara try karein.', 429, code='locked')
    user = profile.user
    if not user.check_password(old):
        cache.set(key, cache.get(key, 0) + 1, LOGIN_LOCK_SECONDS)
        return _err('Purana password ghalat hai.', 401, code='bad_password')
    if len(new) < PASSWORD_MIN:
        return _err(f'Naya password kam az kam {PASSWORD_MIN} harf ka ho.')
    if len(new) > PASSWORD_MAX:
        return _err('Naya password bohat lamba hai.')
    if new == old:
        return _err('Naya password purane se alag ho.')
    keep = str(d.get('push_token') or '').strip()
    with transaction.atomic():
        user.set_password(new)
        user.save(update_fields=['password'])
        others = VendorPushToken.objects.filter(profile=profile)
        if keep:
            others = others.exclude(token=keep)
        others.delete()
    cache.delete(key)
    return JsonResponse({'ok': True, 'message': 'Password badal gaya. Doosre phones par dobara login karna hoga.',
                         'token': _make_token(profile)})


@vendor_api(['POST'])
def api_account_delete(request, profile):
    """POST /api/vendor/account/delete/   body: {password, confirm: true}

    Rules web `delete_account_vendor` jaise: password dobara (5 galat -> 10 minute, web ke saath ek hi counter), tick
    (confirm), koi order chal raha ho to nahi. Phir store + personal data saaf, products chhup jate hain, login band
    (profile row hisaab ke liye rehti hai), push token hat jate hain. Ye wapas nahi hota.
    """
    d = _data(request)
    user = profile.user
    tries_key = f'delete_account:{user.pk}'          # web wala hi counter
    if cache.get(tries_key, 0) >= DELETE_MAX_TRIES:
        return _err('Bohat zyada ghalat koshishen. 10 minute baad dobara try karein.', 429, code='locked')
    if str(d.get('confirm')).strip().lower() not in ('1', 'true', 'yes', 'on'):
        return _err('Account delete karne ke liye tasdeeq (confirm) zaroori hai.', 400, code='confirm')
    password = d.get('password') or ''
    if not password or not isinstance(password, str) or not user.check_password(password):
        cache.set(tries_key, cache.get(tries_key, 0) + 1, DELETE_LOCK_SECONDS)
        return _err('Password ghalat hai. Account delete nahi hua.', 401, code='bad_password')
    cache.delete(tries_key)
    try:
        with transaction.atomic():
            locked = VendorProfile.objects.select_for_update().select_related('user', 'vendor').get(pk=profile.pk)
            if vendor_has_active_orders(locked.vendor):
                return _err('Abhi aap ke store ke orders chal rahe hain. Pehle unhein mukammal ya reject karein, phir '
                            'account delete karein.', 409, code='open_orders')
            wipe_vendor_account(locked.user)
    except Exception:
        logger.exception('Vendor app account delete failed')
        return _err('Kuch masla aa gaya. Account delete nahi hua - support se rabta karein.', 500, code='error')
    logger.info('Vendor %s account deleted (app)', profile.pk)
    return JsonResponse({'ok': True, 'message': 'Aap ka vendor account aur store ka data hata diya gaya hai.'})
