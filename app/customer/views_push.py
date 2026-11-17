"""Native app (APK) push: Firebase token register / unregister + icon badge count (login wale users: customer, vendor, rider)."""
import json

from django.http import HttpResponse, JsonResponse
from .vendor_access import get_vendor_profile
from django.views.decorators.http import require_GET, require_POST

from .. import push_service
from ..models import FcmDevice

SERVICE_WORKER_JS = r"""
// Purana service worker (PWA) hata diya gaya hai. Ye chhota script purane phones se usay khud hata deta hai
// (saved cache saaf + unregister + page ek baar reload). Kuch mahine baad ye view aur URL bhi hata sakte hain.
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) {
  e.waitUntil((async function () {
    try { var keys = await caches.keys(); await Promise.all(keys.map(function (k) { return caches.delete(k); })); } catch (err) {}
    try { await self.registration.unregister(); } catch (err) {}
    try { var cs = await self.clients.matchAll({type: 'window'}); cs.forEach(function (c) { try { c.navigate(c.url); } catch (err) {} }); } catch (err) {}
  })());
});
"""


@require_GET
def push_service_worker(request):
    resp = HttpResponse(SERVICE_WORKER_JS, content_type='application/javascript')
    resp['Service-Worker-Allowed'] = '/'
    resp['Cache-Control'] = 'no-cache'
    return resp


@require_POST
def fcm_register(request):
    """APK login ke baad apna FCM token jodti hai (ek phone = ek token; naya login ho to token naye user ka)."""
    if not request.user.is_authenticated:
        return JsonResponse({'success': False, 'message': 'Please log in.'}, status=401)
    try:
        data = json.loads(request.body or b'{}')
        token = str(data.get('token') or '').strip()
        app = str(data.get('app') or 'rider').strip().lower()
        act = str(data.get('act') or '') == '1'     # APK mein Accept/Decline buttons wali service hai (WebView user-agent marker)
    except (ValueError, AttributeError):
        return JsonResponse({'success': False, 'message': 'Galat data.'}, status=400)
    if not (20 <= len(token) <= 4096) or app not in _FCM_APPS:
        return JsonResponse({'success': False, 'message': 'Galat token.'}, status=400)
    FcmDevice.objects.update_or_create(
        token_hash=FcmDevice.hash_token(token),
        defaults={'user': request.user, 'token': token, 'app': app,
                  'platform': 'android-act' if (act and app in ('rider', 'vendor')) else 'android'},
    )
    return JsonResponse({'success': True})


@require_POST
def fcm_unregister(request):
    """Logout par token hata do, taake purane user ko is phone par push na jaye."""
    if not request.user.is_authenticated:
        return JsonResponse({'success': False}, status=401)
    try:
        token = str(json.loads(request.body or b'{}').get('token') or '').strip()
    except (ValueError, AttributeError):
        token = ''
    if token:
        FcmDevice.objects.filter(user=request.user, token_hash=FcmDevice.hash_token(token)).delete()
    return JsonResponse({'success': True})


# ---- App icon badge (number on the home-screen icon) ------------------------
_PORTALS = ('vendor', 'rider', 'shop', 'investor', 'erp')


def _badge_count(user, portal):
    """Icon par kitni cheezein intezar mein hain (0 = badge hata do). Kabhi exception nahi uthata.
    vendor: naye (pending) orders | rider: offers + assigned (abhi pickup nahi hua)
    shop: chalu orders | investor/erp: unread notifications."""
    if not user.is_authenticated:
        return 0
    try:
        from ..models import DeliveryInfo, Notification, SaleOrder
        if portal not in _PORTALS:    # page ne nahi batayaa: user ke role se andaza
            portal = ('vendor' if get_vendor_profile(user) else
                      'rider' if getattr(user, 'rider_profile', None) else
                      'shop' if getattr(user, 'customer_profile', None) else 'erp')
        if portal == 'vendor':
            from .vendor_access import accessible_profiles
            ids = [p.vendor_id for p in accessible_profiles(user)]
            return SaleOrder.objects.filter(vendor_id__in=ids, status='pending').count() if ids else 0
        if portal == 'rider':
            rp = getattr(user, 'rider_profile', None)
            if not rp:
                return 0
            from . import dispatch
            from .views_rider_portal import ACTIVE_STATUSES, MAX_ACTIVE_ORDERS, _offers_qs
            offers = len(dispatch.visible_orders(_offers_qs(), rp, MAX_ACTIVE_ORDERS, ACTIVE_STATUSES)) if rp.is_online else 0
            return offers + DeliveryInfo.objects.filter(rider=rp, status='assigned').count()
        if portal == 'shop':
            cp = getattr(user, 'customer_profile', None)
            if not cp or not getattr(cp, 'customer_id', None):
                return 0
            from .store_orders import OPEN_ORDER_STATUSES
            return SaleOrder.objects.filter(customer_id=cp.customer_id, status__in=OPEN_ORDER_STATUSES).count()
        return Notification.objects.filter(user=user, is_read=False).count()     # investor + erp
    except Exception:
        return 0
