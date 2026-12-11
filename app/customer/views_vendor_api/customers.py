"""Vendor app: create a customer account on behalf of a customer who finds sign-up difficult.

The vendor enters only name + phone (address optional). The server creates the account with a random
temporary password and returns it ONCE, with a ready-to-send WhatsApp message. The customer logs in with
phone + that password and changes it from Account > Change password. Nothing new is stored (no migration).
"""
import logging
import secrets
import string
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import JsonResponse

from ...models import Customer, CustomerAddress, CustomerProfile
from ...utils.password_policy import password_errors
from ..views_customer_auth import is_valid_phone, normalize_phone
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
        logger.warning('vendor %s: customer create integrity error', profile.pk, exc_info=True)
        return _err('This phone number is already registered.', 409, code='phone_exists')

    logger.info('vendor %s created customer account %s', profile.pk, customer.pk)     # never log the password
    shop = profile.business_name or 'our shop'
    app_url = str(getattr(settings, 'CUSTOMER_APP_DOWNLOAD_URL', '') or '').strip()
    text = (f'Hello {parts[0]}! {shop} has created your customer account.\n'
            + (f'Open the shop: {app_url}\n' if app_url else '')
            + f'Phone: {phone_raw}\nPassword: {password}\n'
            'Open the link (in Chrome) and log in with these details. After logging in, please change your password '
            'from Account > Change password.')
    return JsonResponse({
        'ok': True,
        'customer': {'id': customer.pk, 'name': customer.name, 'phone': phone},
        'temp_password': password,
        'message_text': text,
        'whatsapp_url': f"https://wa.me/{phone.lstrip('+')}?text={quote(text)}",
        'message': f'Account created for {customer.name}.',
    }, status=201)
