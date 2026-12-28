"""Vendor app: create a customer account on behalf of a customer who finds sign-up difficult.

The vendor enters only name + phone (address optional). The server creates the account with a random
temporary password and returns it ONCE, with a ready-to-send WhatsApp message. The customer logs in with
phone + that password and changes it from Account > Change password. Nothing new is stored (no migration).
"""
import logging
import secrets
import string
from datetime import timedelta
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone

from ...models import Customer, CustomerAddress, CustomerProfile
from ...utils.password_policy import password_errors
from ..views_customer_auth import is_valid_phone, normalize_phone
from ..views_magic_login import build_login_link
from .core import _data, _err, vendor_api

logger = logging.getLogger('app.customer.views_vendor_api')

_LETTERS = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ'      # no look-alike characters (i, l, o, I, L, O)
_DIGITS = '23456789'
DAY_SECONDS = 24 * 3600


def _temp_password(hints):
    """8 random characters with at least one letter and one digit that also passes the password policy."""
    for _ in range(30):
        pw = ''.join(secrets.choice(_LETTERS + _DIGITS) for _ in range(8))
        if (any(c in _LETTERS for c in pw) and any(c in _DIGITS for c in pw)
                and not password_errors(pw, hints)):
            return pw
    raise RuntimeError('could not generate a temporary password')


def _today_limit():
    return int(getattr(settings, 'VENDOR_CUSTOMER_CREATE_PER_DAY', 50))


@vendor_api(['POST'])
def api_customer_create(request, profile):
    """POST {name, phone, address?, city?} -> new customer account + one-time temporary password."""
    d = _data(request)
    key = f'vendor_cust_create:{profile.pk}'
    used = cache.get(key, 0)
    if used >= _today_limit():
        return _err('You have created too many customer accounts today. Please try again tomorrow.', 429,
                    code='rate_limited')
    cache.set(key, used + 1, DAY_SECONDS)       # every attempt counts (stops phone-number guessing)

    name = str(d.get('name') or '').strip()[:100]
    phone_raw = str(d.get('phone') or '').strip()[:20]
    address = str(d.get('address') or '').strip()[:500]
    city = str(d.get('city') or '').strip()[:100]

    if len(name) < 3:
        return _err('Enter the customer\'s full name.', code='name')
    if not phone_raw or not is_valid_phone(phone_raw):
        return _err('Enter a valid phone number (03XXXXXXXXX).', code='phone')
    if address and (len(address) < 10 or not city):
        return _err('For an address, enter the full address and the city (or leave both empty).', code='address')

    phone = normalize_phone(phone_raw)
    if Customer.objects.filter(contact_number=phone).exists():
        return _err('This phone number is already registered. The customer can log in, or use "Forgot password" in the app.',
                    409, code='phone_exists')

    password = _temp_password((name, phone))
    try:
        with transaction.atomic():
            base = phone.replace('+', '').replace(' ', '')
            username, n = base, 1
            while User.objects.filter(username=username).exists():
                username, n = f'{base}_{n}', n + 1
            parts = name.split()
            user = User.objects.create_user(
                username=username, email='', password=password,
                first_name=parts[0], last_name=' '.join(parts[1:]))
            customer = Customer.objects.create(
                name=name, contact_number=phone, email='',
                address=f'{address}, {city}' if address else '', customer_code=f'CUS-{user.id:05d}')
            CustomerProfile.objects.create(customer=customer, user=user, phone_verified=False, email_verified=False)
            if address:
                CustomerAddress.objects.create(
                    customer=customer, address_type='home', full_name=name, phone=phone,
                    address_line_1=address, city=city, is_default=True)
    except IntegrityError:
        logger.warning('shopkeeper %s: customer create integrity error', profile.pk, exc_info=True)
        return _err('This phone number is already registered.', 409, code='phone_exists')

    logger.info('shopkeeper %s created customer account %s', profile.pk, customer.pk)     # never log the password
    shop = profile.business_name or 'our shop'
    app_url = str(getattr(settings, 'CUSTOMER_APP_DOWNLOAD_URL', '') or '').strip()
    try:
        login_link = build_login_link(user, request)
    except Exception:           # the message still works with phone + password
        logger.warning('shopkeeper %s: could not build login link', profile.pk, exc_info=True)
        login_link = ''
    text = (f'Hello {parts[0]}! {shop} has created your customer account.\n'
            + (f'Tap to log in with one tap (works once, valid 3 days): {login_link}\n' if login_link else '')
            + (f'Open the shop: {app_url}\n' if app_url else '')
            + f'{"Or log in" if login_link else "Log in"} with Phone: {phone_raw} and Password: {password}\n'
            'Please open the link in Chrome. After logging in, please change your password '
            'from Account > Change password.')
    return JsonResponse({
        'ok': True,
        'customer': {'id': customer.pk, 'name': customer.name, 'phone': phone},
        'temp_password': password,
        'login_link': login_link,
        'message_text': text,
        'whatsapp_url': f"https://wa.me/{phone.lstrip('+')}?text={quote(text)}",
        'message': f'Account created for {customer.name}.',
    }, status=201)


RESEND_MAX_DAYS = 14          # only accounts created in the last 14 days ...
RESEND_PER_CUSTOMER_DAY = 5   # ... and at most 5 links per customer per day


@vendor_api(['POST'])
def api_customer_resend_link(request, profile):
    """POST {phone} -> a NEW one-tap login link for a customer who has never logged in yet.

    Safety rule: a link is issued only while the account is unused (the customer has never logged in) and is at most
    RESEND_MAX_DAYS old. Otherwise a vendor could take over any customer's account. A customer who has already logged
    in once uses "Forgot password" instead. No new table (nothing is stored).
    """
    d = _data(request)
    key = f'vendor_cust_create:{profile.pk}'           # shares the daily limit with account creation
    used = cache.get(key, 0)
    if used >= _today_limit():
        return _err('You have sent too many links today. Please try again tomorrow.', 429, code='rate_limited')
    cache.set(key, used + 1, DAY_SECONDS)

    phone_raw = str(d.get('phone') or '').strip()[:20]
    if not phone_raw or not is_valid_phone(phone_raw):
        return _err('Enter a valid phone number (03XXXXXXXXX).', code='phone')
    phone = normalize_phone(phone_raw)

    customer = Customer.objects.filter(contact_number=phone).first()
    prof = getattr(customer, 'portal_profile', None) if customer is not None else None
    user = getattr(prof, 'user', None)
    not_found = 'No customer account was found for this phone number. You can create one.'
    if user is None or user.is_staff or user.is_superuser or not user.is_active:
        return _err(not_found, 404, code='not_found')

    per_cust = f'vendor_cust_resend:{customer.pk}'
    if cache.get(per_cust, 0) >= RESEND_PER_CUSTOMER_DAY:
        return _err('Too many links were sent to this customer today. Please try again tomorrow.', 429, code='rate_limited')
    cache.set(per_cust, cache.get(per_cust, 0) + 1, DAY_SECONDS)

    fresh = user.last_login is None and prof.last_login_at is None
    recent = user.date_joined >= timezone.now() - timedelta(days=RESEND_MAX_DAYS)
    if not (fresh and recent):
        return _err('This customer has already used the account, so a new link cannot be sent from here. '
                    'Ask the customer to log in, or use "Forgot password" on the login page.', 403, code='not_eligible')

    link = build_login_link(user, request)
    if not link:
        return _err('Could not create the link. Please try again.', 500, code='error')
    logger.info('shopkeeper %s re-sent a login link to customer %s', profile.pk, customer.pk)
    shop = profile.business_name or 'our shop'
    first = (customer.name or '').split()[0] if customer.name else 'there'
    text = (f'Hello {first}! Here is your new login link for {shop}.\n'
            f'Tap to log in with one tap (works once, valid 3 days): {link}\n'
            'Please open the link in Chrome. After logging in, you can change your password '
            'from Account > Change password.')
    return JsonResponse({
        'ok': True,
        'customer': {'id': customer.pk, 'name': customer.name, 'phone': phone},
        'login_link': link,
        'message_text': text,
        'whatsapp_url': f"https://wa.me/{phone.lstrip('+')}?text={quote(text)}",
        'message': f'New link ready for {customer.name}.',
    })


RESET_PER_CUSTOMER_DAY = 3     # at most 3 manual resets per customer per day


@vendor_api(['POST'])
def api_customer_reset_password(request, profile):
    """POST {phone} -> a NEW temporary password + one-tap link for a customer who forgot the password.

    Manual flow (no WhatsApp automation): the vendor sends the returned message by WhatsApp himself.
    Safety rule: only a customer who has ordered from THIS vendor, or whose account is still unused and recent
    (created in the last RESEND_MAX_DAYS days), can be reset. Otherwise a vendor could take over any customer's
    account. Staff / admin / inactive accounts are never touched. Nothing new is stored (no migration).
    """
    from ...models import SaleOrder

    d = _data(request)
    key = f'vendor_cust_create:{profile.pk}'           # shares the daily limit with account creation
    used = cache.get(key, 0)
    if used >= _today_limit():
        return _err('You have done too many customer actions today. Please try again tomorrow.', 429,
                    code='rate_limited')
    cache.set(key, used + 1, DAY_SECONDS)

    phone_raw = str(d.get('phone') or '').strip()[:20]
    if not phone_raw or not is_valid_phone(phone_raw):
        return _err('Enter a valid phone number (03XXXXXXXXX).', code='phone')
    phone = normalize_phone(phone_raw)

    customer = Customer.objects.filter(contact_number=phone).first()
    prof = getattr(customer, 'portal_profile', None) if customer is not None else None
    user = getattr(prof, 'user', None)
    if user is None or user.is_staff or user.is_superuser or not user.is_active:
        return _err('No customer account was found for this phone number. You can create one.', 404, code='not_found')

    per_cust = f'vendor_cust_reset:{customer.pk}'
    if cache.get(per_cust, 0) >= RESET_PER_CUSTOMER_DAY:
        return _err('Too many resets for this customer today. Please try again tomorrow.', 429, code='rate_limited')
    cache.set(per_cust, cache.get(per_cust, 0) + 1, DAY_SECONDS)

    vendor = getattr(profile, 'vendor', None)
    has_order = bool(vendor) and SaleOrder.objects.filter(customer=customer, vendor=vendor).exists()
    fresh_recent = (user.last_login is None and prof.last_login_at is None
                    and user.date_joined >= timezone.now() - timedelta(days=RESEND_MAX_DAYS))
    if not (has_order or fresh_recent):
        return _err('This customer has no order with your shop, so you cannot reset the password from here. '
                    'Ask the customer to use "Forgot password" on the login page.', 403, code='not_eligible')

    password = _temp_password((customer.name or '', phone))
    user.set_password(password)
    user.save(update_fields=['password'])
    try:
        login_link = build_login_link(user, request)        # built AFTER the new password (old links stop working)
    except Exception:
        logger.warning('shopkeeper %s: could not build login link', profile.pk, exc_info=True)
        login_link = ''
    logger.info('shopkeeper %s reset the password of customer %s', profile.pk, customer.pk)   # never log the password

    shop = profile.business_name or 'our shop'
    first = (customer.name or '').split()[0] if customer.name else 'there'
    text = (f'Hello {first}! {shop} has reset your password.\n'
            + (f'Tap to log in with one tap (works once, valid 3 days): {login_link}\n' if login_link else '')
            + f'{"Or log in" if login_link else "Log in"} with Phone: {phone_raw} and Password: {password}\n'
            'Please open the link in Chrome. After logging in, please change your password '
            'from Account > Change password.')
    return JsonResponse({
        'ok': True,
        'customer': {'id': customer.pk, 'name': customer.name, 'phone': phone},
        'temp_password': password,
        'login_link': login_link,
        'message_text': text,
        'whatsapp_url': f"https://wa.me/{phone.lstrip('+')}?text={quote(text)}",
        'message': f'Password reset for {customer.name}.',
    })
