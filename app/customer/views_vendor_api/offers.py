"""offers - part of views_vendor_api (split from the old single file; logic unchanged)."""

import logging

from datetime import datetime, timedelta
from decimal import Decimal
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from ...models import Product, ProductOffer
from .. import product_offers as offers_engine, store_orders
from ..thumbs import thumb_url

from .core import _data, _err, _media_url, vendor_api
from .dashboard import _money
from .order_detail import _iso
from .products import _REQUEST_KEY_RE, _validation_err
from .coupons import COUPON_TRUE

logger = logging.getLogger('app.customer.views_vendor_api')


def _offer_not_found():
    return _err('Offer nahi mila.', 404, code='not_found')


def _owned_offer(profile, pk, lock=False):
    qs = ProductOffer.objects.filter(pk=pk, profile=profile).select_related('product', 'product__category')
    if lock:
        qs = qs.select_for_update(of=('self',))
    return qs.first()


def _parse_ymd(v):
    try:
        return datetime.strptime(str(v or '').strip(), '%Y-%m-%d').date()
    except ValueError:
        return None


def _offer_ends_on(o):
    """Aakhri din (shamil), local date."""
    return timezone.localtime(o.ends_at - timedelta(seconds=1)).date()


def _offer_share_text(o, store):
    regular, offer_price = offers_engine.prices(o.product, o.discount_percent)
    pct = f'{o.discount_percent:g}'
    return '\n'.join([
        f'🔥 {store} par offer: {o.product.name}',
        f'{pct}% off - Rs. {offer_price:,.0f} (pehle Rs. {offers_engine.base_price(o.product):,.0f})',
        f'{_offer_ends_on(o).isoformat()} tak.',
    ])


def _offer_json(o, store='', now_=None):
    p = o.product
    now_ = now_ or timezone.now()
    state = offers_engine.offer_state(o, now_)
    regular, offer_price = offers_engine.prices(p, o.discount_percent)
    days_left = None
    if state in ('live', 'scheduled'):
        days_left = max(0, (_offer_ends_on(o) - timezone.localtime(now_).date()).days + 1)
    return {
        'id': o.pk,
        'product': {'id': p.pk, 'name': p.name, 'image': _media_url(p.image), 'thumb': thumb_url(p.image),
                    'category': p.category.name if p.category_id else ''},
        'discount_percent': _money(o.discount_percent),
        'base_price': _money(offers_engine.base_price(p)),
        'regular_price': _money(regular),
        'offer_price': _money(offer_price),
        'product_discount': _money(p.discount_percentage),
        'effective': offer_price < regular,      # false: product ka apna discount offer se bara/barabar hai (offer ka asar nahi)
        'starts_on': timezone.localtime(o.starts_at).date().isoformat(),
        'ends_on': _offer_ends_on(o).isoformat(),
        'is_active': bool(o.is_active),
        'state': state,
        'days_left': days_left,
        'max_percent': _money(offers_engine.max_allowed_percent(o.profile, p)),
        'created_at': _iso(o.created_at),
        'share_text': _offer_share_text(o, store),
    }


def _offers_payload(profile):
    now_ = timezone.now()
    store = store_orders.store_name(profile.vendor.pk)
    rows = list(ProductOffer.objects.filter(profile=profile).select_related('product', 'product__category', 'profile')
                .order_by('-created_at', '-pk')[:offers_engine.MAX_VENDOR_OFFERS])
    summary = {'total': len(rows), 'max': offers_engine.MAX_VENDOR_OFFERS, 'live': 0, 'scheduled': 0, 'paused': 0, 'ended': 0}
    out = []
    for o in rows:
        j = _offer_json(o, store, now_)
        summary[j['state']] += 1
        out.append(j)
    return {'summary': summary, 'offers': out,
            'limits': {'min_percent': _money(offers_engine.MIN_OFFER_PERCENT),
                       'max_percent': _money(offers_engine.MAX_OFFER_PERCENT),
                       'max_days': offers_engine.MAX_OFFER_DAYS}}


def _one_offer_json(profile, o):
    fresh = _owned_offer(profile, o.pk)
    return _offer_json(fresh, store_orders.store_name(profile.vendor.pk)) if fresh else None


def _offer_overlap(product, starts_at, ends_at, exclude_pk=None):
    """Is product par isi dauran koi aur (chalu, abhi khatam nahi) offer?"""
    qs = ProductOffer.objects.filter(product=product, is_active=True, starts_at__lt=ends_at,
                                     ends_at__gt=max(timezone.now(), starts_at))
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs.exists()


def _clean_offer(profile, product, d, existing=None):
    """-> (pct, starts_at, ends_at, errors). Create aur edit dono ke liye."""
    errors = []
    try:
        pct = Decimal(str(d.get('discount_percent')).strip())
        if not pct.is_finite():
            raise ValueError
    except Exception:
        return None, None, None, ['Discount % sahi likhein (maslan 15).']
    pct = pct.quantize(Decimal('0.01'))
    cap = offers_engine.max_allowed_percent(profile, product)
    if pct < offers_engine.MIN_OFFER_PERCENT:
        errors.append(f'Discount kam az kam {offers_engine.MIN_OFFER_PERCENT:g}% hona chahiye.')
    elif pct > cap:
        if cap < offers_engine.MIN_OFFER_PERCENT:
            errors.append('Is product par offer nahi ban sakta (commission ki hadd ke baad gunjaish nahi).')
        else:
            errors.append(f'Is product par zyada se zyada {cap:g}% offer ho sakta hai.')

    today = timezone.localtime(timezone.now()).date()
    start = _parse_ymd(d.get('starts_on')) if str(d.get('starts_on') or '').strip() else (
        timezone.localtime(existing.starts_at).date() if existing else today)
    end = _parse_ymd(d.get('ends_on'))
    if start is None:
        errors.append('Shuru ki tareekh sahi nahi (YYYY-MM-DD).')
    if end is None:
        errors.append('Khatam hone ki tareekh sahi nahi (YYYY-MM-DD).')
    if errors:
        return None, None, None, errors
    if end < start:
        return None, None, None, ['Khatam ki tareekh shuru se pehle nahi ho sakti.']
    if (end - start).days + 1 > offers_engine.MAX_OFFER_DAYS:
        return None, None, None, [f'Offer zyada se zyada {offers_engine.MAX_OFFER_DAYS} din ka ho sakta hai.']
    if end < today:
        return None, None, None, ['Khatam ki tareekh guzar chuki hai.']
    if existing is None and start < today:
        return None, None, None, ['Shuru ki tareekh aaj ya baad ki rakhein.']
    if existing is not None and timezone.localtime(existing.starts_at).date() != start:
        if existing.starts_at <= timezone.now():
            return None, None, None, ['Chalu offer ki shuruaat nahi badal sakte. Sirf discount ya khatam ki tareekh badlein.']
        if start < today:
            return None, None, None, ['Shuru ki tareekh aaj ya baad ki rakhein.']
    starts_at, ends_at = offers_engine.window_from_dates(start, end)
    if existing is not None and timezone.localtime(existing.starts_at).date() == start:
        starts_at = existing.starts_at
    return pct, starts_at, ends_at, []


@vendor_api(['GET'])
def api_offer_products(request, profile):
    """GET /api/vendor/offers/products/?q=   -> offer ke liye products (sirf approved + chalu), `max_percent` ke saath."""
    q = str(request.GET.get('q') or '').strip()[:60]
    qs = Product.objects.filter(vendor=profile.vendor, approval_status='approved', is_active=True).select_related('category')
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(barcode__icontains=q))
    rows = list(qs.order_by('name')[:50])
    now_ = timezone.now()
    busy = set(ProductOffer.objects.filter(product__in=rows, is_active=True, ends_at__gt=now_)
               .values_list('product_id', flat=True))
    out = []
    for p in rows:
        out.append({
            'id': p.pk, 'name': p.name, 'image': _media_url(p.image), 'thumb': thumb_url(p.image),
            'category': p.category.name if p.category_id else '',
            'base_price': _money(offers_engine.base_price(p)),
            'regular_price': _money(offers_engine.prices(p, 0)[0]),
            'product_discount': _money(p.discount_percentage),
            'max_percent': _money(offers_engine.max_allowed_percent(profile, p)),
            'has_offer': p.pk in busy,
        })
    return JsonResponse({'ok': True, 'products': out})


@vendor_api(['GET', 'POST'])
def api_offers(request, profile):
    """GET  /api/vendor/offers/   -> {summary, offers[], limits} (sirf apne, naya pehle)
    POST /api/vendor/offers/   -> naya offer: product_id, discount_percent, starts_on? (YYYY-MM-DD, default aaj),
    ends_on (YYYY-MM-DD, shamil), request_key? (8-64 akshar: double tap / retry par dobara offer na bane).
    Offer sirf approved product par; us din tak jis din ends_on hai. Product ki asli price nahi badalti."""
    vendor = profile.vendor
    if request.method == 'GET':
        return JsonResponse({'ok': True, **_offers_payload(profile)})

    d = _data(request)
    rk = str(d.get('request_key') or '')
    rk = rk if _REQUEST_KEY_RE.match(rk) else ''
    done_key = lock_key = ''
    if rk:
        done_key = f'vendor_offer_add:{vendor.pk}:{rk}'
        lock_key = done_key + ':lock'
        prev = cache.get(done_key)
        if prev:
            fresh = _owned_offer(profile, prev)
            if fresh is not None:
                return JsonResponse({'ok': True, 'message': 'Yeh offer pehle hi ban chuka hai.', 'duplicate': True,
                                     'offer': _one_offer_json(profile, fresh), **_offers_payload(profile)})
        if not cache.add(lock_key, 1, 30):
            return _err('Offer ban raha hai, thora intezar karein.', 409, code='in_progress')

    try:
        try:
            pid = int(d.get('product_id'))
        except (TypeError, ValueError):
            return _validation_err(['Product chunein.'])
        if ProductOffer.objects.filter(profile=profile).count() >= offers_engine.MAX_VENDOR_OFFERS:
            return _err(f'Zyada se zyada {offers_engine.MAX_VENDOR_OFFERS} offers ho sakte hain. Purane delete karein.', 400,
                        code='limit')
        try:
            with transaction.atomic():
                product = Product.objects.select_for_update().filter(pk=pid, vendor=vendor).first()
                if product is None:
                    return _err('Product nahi mila.', 404, code='not_found')
                if product.approval_status != 'approved' or not product.is_active:
                    return _validation_err(['Offer sirf approved aur chalu product par lag sakta hai.'])
                pct, starts_at, ends_at, errors = _clean_offer(profile, product, d)
                if errors:
                    return _validation_err(errors)
                if _offer_overlap(product, starts_at, ends_at):
                    return _err('Is product par isi dauran pehle se offer hai. Pehle usay badlein ya band karein.', 409,
                                code='overlap')
                o = ProductOffer.objects.create(product=product, profile=profile, discount_percent=pct,
                                                starts_at=starts_at, ends_at=ends_at, request_key=rk)
        except Exception:
            logger.exception('Vendor API offer create error')
            return _err('Offer nahi bana, dobara koshish karein.', 500, code='server')
        if done_key:
            cache.set(done_key, o.pk, 600)
    finally:
        if lock_key:
            cache.delete(lock_key)

    return JsonResponse({'ok': True, 'message': 'Offer ban gaya.', 'offer': _one_offer_json(profile, o),
                         **_offers_payload(profile)})


@vendor_api(['POST'])
def api_offer_edit(request, profile, pk):
    """POST /api/vendor/offers/<id>/   body: discount_percent, ends_on, starts_on? (product nahi badalta).
    Khatam offer nahi badalta. Chalu offer ki shuruaat nahi badalti."""
    d = _data(request)
    with transaction.atomic():
        o = _owned_offer(profile, pk, lock=True)
        if o is None:
            return _offer_not_found()
        if o.ends_at <= timezone.now():
            return _err('Khatam offer badal nahi sakte. Naya offer banayein.', 409, code='ended')
        product = o.product
        pct, starts_at, ends_at, errors = _clean_offer(profile, product, d, existing=o)
        if errors:
            return _validation_err(errors)
        if o.is_active and _offer_overlap(product, starts_at, ends_at, exclude_pk=o.pk):
            return _err('Is product par isi dauran doosra offer hai.', 409, code='overlap')
        o.discount_percent, o.starts_at, o.ends_at = pct, starts_at, ends_at
        o.save(update_fields=['discount_percent', 'starts_at', 'ends_at', 'updated_at'])
    return JsonResponse({'ok': True, 'message': 'Offer update ho gaya.', 'offer': _one_offer_json(profile, o),
                         **_offers_payload(profile)})


@vendor_api(['POST'])
def api_offer_toggle(request, profile, pk):
    """POST /api/vendor/offers/<id>/toggle/   body: {active?: true|false}   (na ho to ulta)."""
    d = _data(request)
    with transaction.atomic():
        o = _owned_offer(profile, pk, lock=True)
        if o is None:
            return _offer_not_found()
        want = (not o.is_active) if 'active' not in d else (d.get('active') in COUPON_TRUE)
        if want and o.ends_at <= timezone.now():
            return _err('Khatam offer dobara chalu nahi ho sakta. Naya offer banayein.', 409, code='ended')
        if want and _offer_overlap(o.product, o.starts_at, o.ends_at, exclude_pk=o.pk):
            return _err('Is product par isi dauran doosra offer chalu hai.', 409, code='overlap')
        if o.is_active != want:
            o.is_active = want
            o.save(update_fields=['is_active', 'updated_at'])
    return JsonResponse({'ok': True, 'message': 'Offer chalu ho gaya.' if want else 'Offer band ho gaya.',
                         'offer': _one_offer_json(profile, o), **_offers_payload(profile)})


@vendor_api(['POST'])
def api_offer_delete(request, profile, pk):
    """POST /api/vendor/offers/<id>/delete/   Offer ka hisaab kahin nahi jata (orders mein price pehle hi likhi hoti hai), isliye asli delete."""
    with transaction.atomic():
        o = _owned_offer(profile, pk, lock=True)
        if o is None:
            return _offer_not_found()
        o.delete()
    return JsonResponse({'ok': True, 'message': 'Offer delete ho gaya.', 'deleted': True, 'id': pk,
                         **_offers_payload(profile)})
