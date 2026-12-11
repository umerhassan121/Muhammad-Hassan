"""One-tap login link for customer accounts created by a vendor (sent in the WhatsApp message).

No new table / migration. The link carries a signed token {user id + fingerprint}. The fingerprint is built from
the user's password hash and last-login times, so the link stops working by itself when:
  * the customer logs in once (web or app)   -> "works once"
  * the password is changed / reset
  * 3 days have passed (MAGIC_LOGIN_MAX_AGE)
A GET only shows a small page that submits itself with JS (POST). Link-preview bots that merely fetch the URL
therefore do not use up the link. Staff / admin accounts can never log in through this link.
"""
import logging

from django.conf import settings
from django.contrib import messages
from django.core import signing
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.crypto import salted_hmac
from django.utils.timezone import now
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from ..decorators import customer_suspension_notice
from ..models import CustomerProfile
from .views_customer_auth import customer_safe_login

logger = logging.getLogger('app.customer.views_magic_login')

SALT = 'customer-magic-login-v1'
FAIL_LIMIT = 20            # wrong / expired tokens per IP ...
FAIL_WINDOW = 600          # ... in 10 minutes


def _max_age():
    return int(getattr(settings, 'MAGIC_LOGIN_MAX_AGE', 3 * 24 * 3600))


def _fingerprint(user, profile):
    raw = f'{user.password}|{user.last_login}|{getattr(profile, "last_login_at", None)}'
    return salted_hmac(SALT, raw).hexdigest()[:20]


def make_login_token(user):
    """Signed token for `user`, or '' if the user has no customer profile."""
    profile = CustomerProfile.objects.filter(user=user).first()
    if profile is None:
        return ''
    return signing.dumps({'u': user.pk, 'f': _fingerprint(user, profile)}, salt=SALT, compress=True)


def build_login_link(user, request=None):
    """Absolute https link for the WhatsApp message ('' if it cannot be built)."""
    token = make_login_token(user)
    if not token:
        return ''
    path = reverse('customer_magic_login', args=[token])
    base = str(getattr(settings, 'SITE_URL', '') or '').rstrip('/')
    if not base and request is not None:
        base = request.build_absolute_uri('/').rstrip('/')
    return f'{base}{path}' if base else ''


def _resolve(token):
    """(user, profile) if the token is valid, still unused and not expired; otherwise None."""
    try:
        data = signing.loads(token, salt=SALT, max_age=_max_age())
        pk, fp = int(data['u']), str(data['f'])
    except Exception:
        return None
    profile = CustomerProfile.objects.filter(user_id=pk).select_related('user', 'customer').first()
    if profile is None or not profile.user.is_active:
        return None
    user = profile.user
    if user.is_staff or user.is_superuser:
        return None
    if _fingerprint(user, profile) != fp:
        return None
    return user, profile


def _ip(request):
    fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return (fwd.split(',')[0].strip() if fwd else request.META.get('REMOTE_ADDR', '')) or ''


@never_cache
@require_http_methods(['GET', 'POST'])
def magic_login(request, token):
    key = f'magic_login_fail:{_ip(request)}'
    if cache.get(key, 0) >= FAIL_LIMIT:
        return render(request, 'customer_portal/magic_login.html', {'state': 'invalid'}, status=429)

    found = _resolve(token)
    if found is None:
        try:
            cache.set(key, cache.get(key, 0) + 1, FAIL_WINDOW)
        except Exception:
            pass
        return render(request, 'customer_portal/magic_login.html', {'state': 'invalid'}, status=400)
    user, profile = found

    if request.method == 'GET':
        if request.user.is_authenticated and request.user.pk == user.pk:
            return redirect('shop_home')
        return render(request, 'customer_portal/magic_login.html', {'state': 'confirm', 'name': profile.customer.name})

    notice = customer_suspension_notice(user)
    if notice:
        messages.error(request, notice)
        return redirect('customer_login')
    customer_safe_login(request, user)  # updates user.last_login -> this link is now used up
    request.session.save()
    profile.last_login_at = now()
    profile.save(update_fields=['last_login_at'])
    logger.info('customer %s logged in through a one-tap link', profile.customer_id)
    messages.success(request, f'🎉 Welcome, {profile.customer.name}! Please set your own password from Account > Change password.')
    return redirect('shop_home')
