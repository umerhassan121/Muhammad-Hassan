"""reviews - part of views_vendor_api (split from the old single file; logic unchanged)."""

from django.db import transaction
from django.db.models import Count
from django.http import JsonResponse
from django.utils.timezone import now
from ...models import OrderReview
from ..views_extras import MAX_REPLY_LEN, save_vendor_reply
from ..views_reviews import _reviewer_name

from .core import _data, _err, vendor_api
from .orders import _parse_page
from .order_detail import _iso


REVIEWS_PAGE_SIZE = 20

REVIEW_FILTERS = ('all', 'unanswered', 'replied')


def _rated_reviews(vendor):
    """Sirf wo reviews jin mein store ko star diye gaye (rider-only rating is vendor ki nahi)."""
    return OrderReview.objects.filter(vendor=vendor, vendor_rating__isnull=False)


def _reviews_summary(vendor):
    """{avg, count, replied, unanswered, bars[5..1]} - filter se alag, hamesha poore reviews ka hisaab."""
    base = _rated_reviews(vendor)
    stars = {r['vendor_rating']: r['n'] for r in base.order_by().values('vendor_rating').annotate(n=Count('id'))}
    count = sum(stars.values())
    unanswered = base.filter(vendor_reply='').count()
    avg = round(sum(k * v for k, v in stars.items()) / count, 1) if count else None
    return {
        'avg': avg,
        'count': count,
        'replied': count - unanswered,
        'unanswered': unanswered,
        'bars': [{'stars': i, 'count': stars.get(i, 0), 'pct': round(stars.get(i, 0) * 100 / count) if count else 0}
                 for i in (5, 4, 3, 2, 1)],
    }


def _review_json(rv):
    return {
        'id': rv.pk,
        'order_id': rv.sale_order_id,
        'order_no': rv.sale_order.order_no,
        'stars': int(rv.vendor_rating or 0),
        'comment': rv.vendor_comment or '',
        'name': _reviewer_name(rv.sale_order),
        'created_at': _iso(rv.created_at),
        'reply': rv.vendor_reply or '',
        'replied_at': _iso(rv.vendor_replied_at),
    }


@vendor_api(['GET'])
def api_reviews(request, profile):
    """GET /api/vendor/reviews/?filter=all|unanswered|replied&stars=1..5&page=1

    -> {summary: {avg, count, replied, unanswered, bars[]}, reviews[] (naya pehle, 20 ka page), has_more, max_reply_len}
    Sirf is vendor ke reviews. Summary / bars filter se alag (hamesha poore). Customer ka naam 'Hadi A.' (privacy).
    Ghalat filter -> 'all', ghalat stars -> sab stars.
    """
    vendor = profile.vendor
    flt = request.GET.get('filter', 'all')
    if flt not in REVIEW_FILTERS:
        flt = 'all'
    try:
        stars = int(request.GET.get('stars') or 0)
    except (TypeError, ValueError):
        stars = 0
    if not 1 <= stars <= 5:
        stars = 0
    page = _parse_page(request.GET.get('page'))

    qs = _rated_reviews(vendor)
    if flt == 'unanswered':
        qs = qs.filter(vendor_reply='')
    elif flt == 'replied':
        qs = qs.exclude(vendor_reply='')
    if stars:
        qs = qs.filter(vendor_rating=stars)
    qs = qs.select_related('sale_order__customer').order_by('-created_at', '-pk')
    start = (page - 1) * REVIEWS_PAGE_SIZE
    rows = list(qs[start:start + REVIEWS_PAGE_SIZE + 1])
    has_more = len(rows) > REVIEWS_PAGE_SIZE
    rows = rows[:REVIEWS_PAGE_SIZE]

    return JsonResponse({
        'ok': True,
        'generated_at': now().isoformat(),
        'filter': flt,
        'stars': stars,
        'page': page,
        'has_more': has_more,
        'summary': _reviews_summary(vendor),
        'reviews': [_review_json(rv) for rv in rows],
        'max_reply_len': MAX_REPLY_LEN,
    })


@vendor_api(['POST'])
def api_review_reply(request, profile, pk):
    """POST /api/vendor/reviews/<id>/reply/   body: {reply: '...'}

    Jawab dein ya badlein; khali `reply` = jawab hata dein. Zyada se zyada 300 akshar (is se lamba -> 400, chupke kaat nahi dete).
    Doosre vendor ka review (ya jis mein store ki rating hi nahi) -> 404.
    """
    raw = _data(request).get('reply')
    if raw is not None and not isinstance(raw, str):
        return _err('Jawab sirf text ho sakta hai.', 400, code='validation')
    text = (raw or '').strip()
    if len(text) > MAX_REPLY_LEN:
        return _err(f'Jawab zyada se zyada {MAX_REPLY_LEN} akshar ka ho sakta hai (abhi {len(text)}).', 400, code='too_long')
    with transaction.atomic():
        rv = _rated_reviews(profile.vendor).select_for_update().filter(pk=pk).first()
        if rv is None:
            return _err('Review nahi mila.', 404, code='not_found')
        saved = save_vendor_reply(rv, text)
    return JsonResponse({
        'ok': True,
        'message': 'Jawab save ho gaya.' if saved else 'Jawab hata diya.',
        'review': _review_json(rv),
        'summary': _reviews_summary(profile.vendor),
    })
