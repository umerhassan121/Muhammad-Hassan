"""Daftar (ERP) ke pages bahar ke accounts se band.

Bahar ka account: vendor, vendor staff, rider ya customer, jo na staff/superuser ho na kisi role (group) mein.
Aise account ko sirf shop/portal aur app API ke raste khulte hain; baqi sab par apne page par bheja jata hai.
Shareholder ke liye alag middleware pehle se hai.
"""
from django.http import JsonResponse
from django.shortcuts import redirect

OPEN_PREFIXES = (
    '/shop/', '/wholesale/', '/salesman/',
    '/api/customer/', '/api/vendor/', '/api/rider/',
    '/static/', '/media/', '/pwa/', '/offline/', '/serviceworker.js', '/manifest.json', '/.well-known/',
    '/login/', '/logout/', '/logout-redirect/', '/accounts/login/', '/accounts/logout/',
    '/track-order/', '/privacy-policy/', '/delete-account/',
)

# (user par reverse relation, us ka apna home)
OUTSIDER_HOMES = (
    ('vendor_profile', 'vendor_dashboard'),
    ('vendor_staff', 'vendor_dashboard'),
    ('rider_profile', 'rider_home'),
    ('customer_profile', 'shop_home'),
)


def outsider_home(user):
    """Bahar ke account ka home URL name; daftar ke account ke liye None."""
    if not user.is_authenticated or user.is_superuser or user.is_staff:
        return None
    for relation, home in OUTSIDER_HOMES:
        if hasattr(user, relation):
            return None if user.groups.exists() else home
    return None


class OfficeAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user is not None and not request.path_info.startswith(OPEN_PREFIXES):
            home = outsider_home(user)
            if home:
                wants_json = (request.path_info.startswith(('/api/', '/ajax/'))
                              or request.headers.get('x-requested-with') == 'XMLHttpRequest'
                              or 'application/json' in request.headers.get('accept', ''))
                if wants_json or request.method not in ('GET', 'HEAD'):
                    return JsonResponse({'success': False, 'message': 'Access denied.'}, status=403)
                return redirect(home)
        return self.get_response(request)
