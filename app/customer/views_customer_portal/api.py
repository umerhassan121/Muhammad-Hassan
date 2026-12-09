"""api - part of views_customer_portal (split from the old single file; logic unchanged)."""

from django.http import JsonResponse
from django.core.cache import cache
from ...models import LiveVisitor

from .helpers import check_otp_verified, get_cart_count_value, get_otp_remaining_seconds


def get_cart_count(request):
    return JsonResponse({
        'success': True,
        'cart_count': get_cart_count_value(request),
    })


def get_live_visitors(request):
    cache_key = 'live_visitor_count'
    count = cache.get(cache_key)
    
    if count is None:
        count = LiveVisitor.get_active_count(seconds=60)
        cache.set(cache_key, count, 10)
    
    if count < 1:
        count = 1
    
    return JsonResponse({
        'success': True,
        'count': count,
    })


def get_otp_remaining_api(request):
    if not request.user.is_authenticated:
        return JsonResponse({'success': False, 'message': 'Login required'})
    
    remaining, otp_obj = get_otp_remaining_seconds(request)
    order_verified = check_otp_verified(request)
    
    if order_verified:
        return JsonResponse({
            'success': True,
            'remaining': 0,
            'is_active': False,
            'verified': True,
        })
    
    return JsonResponse({
        'success': True,
        'remaining': remaining,
        'is_active': remaining > 0,
        'verified': False,
    })
