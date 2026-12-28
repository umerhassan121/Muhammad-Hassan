"""coupons - part of views_vendor_api (split from the old single file; logic unchanged)."""

import logging

from decimal import Decimal
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.http import JsonResponse
from ...models import Coupon, CouponRedemption
from .. import store_orders
from ..views_coupons import MAX_VENDOR_COUPONS, _clean_vendor_coupon

from .core import _data, _err, vendor_api
from .dashboard import _money
from .order_detail import _iso
from .products import _REQUEST_KEY_RE, _validation_err

logger = logging.getLogger('app.customer.views_vendor_api')


COUPON_TRUE = (True, 1, '1', 'true', 'True', 'TRUE', 'on', 'yes')


def _coupon_form(d):
    """JSON body ko `_clean_vendor_coupon` ke form (sab text) mein badlo. Web form jaisa hi: first_order_only='on'."""
    def txt(key):
        v = d.get(key)
        return '' if v is None or isinstance(v, (dict, list)) else str(v).strip()

    form = {k: txt(k) for k in ('code', 'title', 'discount_type', 'value', 'max_discount', 'min_order', 'usage_limit',
                                'per_customer_limit', 'valid_from', 'valid_until')}
    form['first_order_only'] = 'on' if d.get('first_order_only') in COUPON_TRUE else ''
    return form


def _ymd(d):
    """Folder 4: Coupon.starts_on / ends_on seedhi date hain -> 'YYYY-MM-DD' (khali = '')."""
    return d.isoformat() if d else ''


def _coupon_share_text(c, store):
    lines = [f'🎁 {store} par coupon: {c.code}']
    lines.append(f'{c.title} ({c.short_label})' if c.title else c.short_label)
    if c.min_order and c.min_order > 0:
        lines.append(f'Minimum order Rs. {c.min_order:,.0f}')
    if c.first_order_only:
        lines.append('First order only')
    if c.ends_on:
        lines.append(f'{_ymd(c.ends_on)} tak')
    lines.append('Enter the code at checkout to get the discount.')
    return '\n'.join(lines)


def _coupon_json(c, used, given, store=''):
    """`used` = cancelled orders ke baghair istemal; `given` = ab tak diya gaya coupon discount (Rs.)."""
    remaining = None if c.usage_limit is None else max(0, c.usage_limit - used)
    return {
        'id': c.pk, 'code': c.code, 'title': c.title or '', 'label': c.short_label,
        'discount_type': c.discount_type, 'value': _money(c.value),
        'max_discount': _money(c.max_discount) if c.max_discount is not None else None,
        'min_order': _money(c.min_order),
        'usage_limit': c.usage_limit, 'per_customer_limit': c.per_customer_limit,
        'first_order_only': bool(c.first_order_only),
        'valid_from': _ymd(c.starts_on), 'valid_until': _ymd(c.ends_on),
        'is_active': bool(c.is_active), 'status': c.api_status,
        'used': used, 'remaining': remaining, 'given': _money(given),
        'core_locked': used > 0,     # istemal ke baad type / value / code badalna band
        'created_at': _iso(c.created_at),
        'share_text': _coupon_share_text(c, store),
    }


def _coupon_usage(profile, ids=None):
    """{coupon_id: (used, given)} - sirf is store (VendorProfile) ke coupons; cancelled order wali redemption ginti
    mein nahi (Coupon.live_redemptions jaisa)."""
    qs = CouponRedemption.objects.filter(coupon__store=profile).exclude(order__status='cancelled')
    if ids is not None:
        qs = qs.filter(coupon_id__in=ids)
    rows = qs.values('coupon_id').annotate(n=Count('id'), d=Sum('amount'))
    return {r['coupon_id']: (r['n'] or 0, Decimal(r['d'] or 0)) for r in rows}


def _coupon_summary(coupons, usage):
    s = {'total': len(coupons), 'max': MAX_VENDOR_COUPONS, 'active': 0, 'scheduled': 0, 'expired': 0, 'paused': 0,
         'used_total': 0, 'given_total': 0.0}
    given = Decimal('0')
    for c in coupons:
        st = c.api_status
        key = 'expired' if st in ('expired', 'used_up') else st
        if key in s:
            s[key] += 1
        n, g = usage.get(c.pk, (0, Decimal('0')))
        s['used_total'] += n
        given += g
    s['given_total'] = _money(given)
    return s


def _coupons_payload(profile):
    vendor = profile.vendor
    coupons = list(Coupon.objects.filter(store=profile).order_by('-created_at', '-pk'))
    usage = _coupon_usage(profile)
    store = store_orders.store_name(vendor.pk)
    return {
        'summary': _coupon_summary(coupons, usage),
        'coupons': [_coupon_json(c, *usage.get(c.pk, (0, Decimal('0'))), store=store) for c in coupons],
    }


def _one_coupon_json(profile, c):
    usage = _coupon_usage(profile, [c.pk])
    return _coupon_json(c, *usage.get(c.pk, (0, Decimal('0'))), store=store_orders.store_name(profile.vendor.pk))


def _owned_coupon(profile, pk, lock=False):
    qs = Coupon.objects.filter(pk=pk, store=profile)
    return (qs.select_for_update() if lock else qs).first()


def _coupon_not_found():
    return _err('Coupon not found.', 404, code='not_found')


@vendor_api(['GET', 'POST'])
def api_coupons(request, profile):
    """GET  /api/vendor/coupons/   -> {summary, coupons[]} (sirf apne coupons, naya pehle; zyada se zyada 50)
    POST /api/vendor/coupons/   -> naya coupon.

    POST body: code, title?, discount_type (percent | fixed), value, max_discount? (percent par),
    min_order?, usage_limit?, per_customer_limit? (0 = be-had, default 1), first_order_only?, valid_from?, valid_until?
    (YYYY-MM-DD), request_key? (8-64 akshar: double tap / retry par dobara coupon na bane).
    Validation web wali `_clean_vendor_coupon` (percent max 70, code unique, tareekhein)."""
    vendor = profile.vendor
    if request.method == 'GET':
        return JsonResponse({'ok': True, **_coupons_payload(profile)})

    d = _data(request)
    rk = str(d.get('request_key') or '')
    rk = rk if _REQUEST_KEY_RE.match(rk) else ''
    done_key = lock_key = ''
    if rk:
        done_key = f'vendor_coupon_add:{vendor.pk}:{rk}'
        lock_key = done_key + ':lock'
        prev = cache.get(done_key)
        if prev:
            fresh = _owned_coupon(profile, prev)
            if fresh is not None:
                return JsonResponse({'ok': True, 'message': 'This coupon has already been created.', 'duplicate': True,
                                     'coupon': _one_coupon_json(profile, fresh), **_coupons_payload(profile)})
        if not cache.add(lock_key, 1, 30):
            return _err('The coupon is being created, please wait a moment.', 409, code='in_progress')

    try:
        if Coupon.objects.filter(store=profile).count() >= MAX_VENDOR_COUPONS:
            return _err(f'You can have at most {MAX_VENDOR_COUPONS} coupons. Please delete old ones.', 400,
                        code='limit')
        data, errors = _clean_vendor_coupon(_coupon_form(d))
        if errors:
            return _validation_err(errors)
        try:
            with transaction.atomic():
                c = Coupon.objects.create(store=profile, **data)
        except IntegrityError:
            return _validation_err(['This code already exists, please choose another code'])
        except Exception:
            logger.exception('Shopkeeper API coupon create error')
            return _err('Could not create the coupon, please try again.', 500, code='server')
        if done_key:
            cache.set(done_key, c.pk, 600)
    finally:
        if lock_key:
            cache.delete(lock_key)

    return JsonResponse({'ok': True, 'message': f'Coupon {c.code} created.', 'coupon': _one_coupon_json(profile, c),
                         **_coupons_payload(profile)})


@vendor_api(['POST'])
def api_coupon_edit(request, profile, pk):
    """POST /api/vendor/coupons/<id>/   (body create jaisi; `code` kabhi nahi badalta)

    Istemal ho chuke coupon par type / value / max_discount nahi badalte (customer ko jo vada kiya wahi rahe);
    baqi (title, min order, limits, tareekhein) badal sakte hain. `usage_limit` ab tak ke istemal se kam nahi ho sakta."""
    d = _data(request)
    with transaction.atomic():
        c = _owned_coupon(profile, pk, lock=True)
        if c is None:
            return _coupon_not_found()
        used_any = c.redemptions.exists()
        form = _coupon_form(d)
        form['code'] = c.code
        if used_any:
            form['discount_type'] = c.discount_type
            form['value'] = format(c.value, 'f')
            form['max_discount'] = '' if c.max_discount is None else format(c.max_discount, 'f')
        data, errors = _clean_vendor_coupon(form, exclude_pk=c.pk)
        if not errors and data['usage_limit'] is not None:
            live = c.live_redemptions().count()
            if data['usage_limit'] < live:
                errors.append(f'Total uses cannot be lower than {live} (it has already been used that many times)')
        if errors:
            return _validation_err(errors)
        data.pop('code', None)
        for k, v in data.items():
            setattr(c, k, v)
        c.save(update_fields=list(data.keys()))
    return JsonResponse({'ok': True, 'message': f'Coupon {c.code} updated.',
                         'coupon': _one_coupon_json(profile, c), **_coupons_payload(profile)})


@vendor_api(['POST'])
def api_coupon_toggle(request, profile, pk):
    """POST /api/vendor/coupons/<id>/toggle/   body: {active?: true|false}
    `active` dein to wahi set hota hai (retry / double tap par ulta nahi hota); na dein to ulta kar deta hai."""
    d = _data(request)
    with transaction.atomic():
        c = _owned_coupon(profile, pk, lock=True)
        if c is None:
            return _coupon_not_found()
        if 'active' in d and d.get('active') not in (None, ''):
            want = d.get('active') in COUPON_TRUE
        else:
            want = not c.is_active
        if c.is_active != want:
            c.is_active = want
            c.save(update_fields=['is_active'])
    return JsonResponse({'ok': True, 'message': f"{c.code} turned {'on' if c.is_active else 'off'}.",
                         'coupon': _one_coupon_json(profile, c), **_coupons_payload(profile)})


@vendor_api(['POST'])
def api_coupon_delete(request, profile, pk):
    """POST /api/vendor/coupons/<id>/delete/
    Istemal ho chuka coupon delete nahi hota (hisaab ka record na jaye): sirf band hota hai -> `deleted: false`.
    Coupon row lock karke check hota hai, taake isi waqt koi order redeem kare to uska record cascade mein na urre."""
    with transaction.atomic():
        c = _owned_coupon(profile, pk, lock=True)
        if c is None:
            return _coupon_not_found()
        code = c.code
        if c.redemptions.exists():
            if c.is_active:
                c.is_active = False
                c.save(update_fields=['is_active'])
            deleted = False
            msg = f'{code} has already been used, so it was not deleted - it was turned off instead.'
        else:
            c.delete()
            deleted = True
            msg = f'{code} deleted.'
    payload = {'ok': True, 'message': msg, 'deleted': deleted, 'id': pk, **_coupons_payload(profile)}
    if not deleted:
        payload['coupon'] = _one_coupon_json(profile, _owned_coupon(profile, pk))
    return JsonResponse(payload)
