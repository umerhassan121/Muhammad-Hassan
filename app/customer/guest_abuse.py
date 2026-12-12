"""
Guest Step 8: ghalat istemal par nazar (abuse monitoring).

Har guest phone ka pichle GUEST_ABUSE_DAYS (30) din ka hisaab:
    total       sab guest orders
    delivered   delivered / partially_delivered / invoiced
    rejected    cancelled aur reject_reason bhara (store ne reject kiya ya waqt par jawab nahi diya)
    cancelled   cancelled aur reject_reason khali (customer / admin ne cancel kiya)
    open        baqi (abhi chal rahe)
Jis phone ke rejected + cancelled >= GUEST_SUSPECT_ORDERS (3) hon wo "Shak wala" (suspect) hai.
Khud block kabhi nahi hota: sirf admin ko dikhta hai. Setting GUEST_OTP_SUSPECT_ALWAYS=True ho to shak wale
phone se har order par OTP mangta hai.
"""
from datetime import timedelta

from django.conf import settings
from django.db.models import Count, Max, Q
from django.utils.timezone import now

from ..models import SaleOrder
from ..utils.blacklist import blocked_identity

GUEST_PREFIX = 'GST-'
DONE = ('delivered', 'partially_delivered', 'invoiced')


def window_days():
    try:
        return max(int(getattr(settings, 'GUEST_ABUSE_DAYS', 30) or 30), 1)
    except (TypeError, ValueError):
        return 30


def suspect_threshold():
    try:
        return max(int(getattr(settings, 'GUEST_SUSPECT_ORDERS', 3) or 3), 1)
    except (TypeError, ValueError):
        return 3


def _guest_orders(days=None):
    since = now() - timedelta(days=days or window_days())
    return SaleOrder.objects.filter(customer__customer_code__startswith=GUEST_PREFIX, created_at__gte=since)


def phone_stats(days=None):
    """Phone wise hisaab (list of dict), sab se zyada bure (rejected + cancelled) pehle."""
    cancelled_q = Q(status='cancelled')
    rows = (_guest_orders(days).order_by()
            .values('customer_id', 'customer__name', 'customer__contact_number')
            .annotate(total=Count('id'),
                      delivered=Count('id', filter=Q(status__in=DONE)),
                      rejected=Count('id', filter=cancelled_q & ~Q(reject_reason='')),
                      cancelled=Count('id', filter=cancelled_q & Q(reject_reason='')),
                      last_order=Max('created_at')))
    threshold = suspect_threshold()
    out = []
    for r in rows:
        bad = r['rejected'] + r['cancelled']
        phone = r['customer__contact_number'] or ''
        out.append({
            'customer_id': r['customer_id'], 'name': r['customer__name'] or '', 'phone': phone,
            'total': r['total'], 'delivered': r['delivered'], 'rejected': r['rejected'],
            'cancelled': r['cancelled'], 'bad': bad,
            'open': r['total'] - r['delivered'] - bad,
            'last_order': r['last_order'],
            'suspect': bad >= threshold,
            'blocked': blocked_identity(phone=phone) is not None,
        })
    out.sort(key=lambda x: (-x['bad'], -x['total'], x['phone']))
    return out


def summary(rows):
    return {
        'phones': len(rows),
        'orders': sum(r['total'] for r in rows),
        'bad': sum(r['bad'] for r in rows),
        'suspects': sum(1 for r in rows if r['suspect']),
        'blocked': sum(1 for r in rows if r['blocked']),
    }


def is_suspect_phone(phone):
    """Ek phone shak wala hai? (sasti query; sirf setting ON ho tab order par bulaya jata hai)."""
    if not phone:
        return False
    bad = (_guest_orders().filter(customer__contact_number=phone, status='cancelled').count())
    return bad >= suspect_threshold()


def strict_otp_for(phone):
    """GUEST_OTP_SUSPECT_ALWAYS ON ho aur phone shak wala ho to har order par OTP."""
    if not getattr(settings, 'GUEST_OTP_SUSPECT_ALWAYS', False):
        return False
    try:
        return is_suspect_phone(phone)
    except Exception:
        return False
