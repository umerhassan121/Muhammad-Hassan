<<<<<<< HEAD
import json
import os

from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.http import JsonResponse, Http404
from django.shortcuts import redirect
from django.views.static import serve
from app.config import cdn_proxy

# Custom Handlers
handler404 = 'app.views.custom_page_not_found'
handler500 = 'app.views.custom_server_error'


def assetlinks(request):
    """Android TWA (Play Store) verification file, always public."""
    file_path = os.path.join(settings.BASE_DIR, 'assetlinks.json')
    if not os.path.exists(file_path):
        raise Http404("assetlinks.json not found")
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return JsonResponse(data, safe=False)


def serve_static_any(request, path):
    """Serve /static/ even if collectstatic did not run: STATIC_ROOT first, then the source static folders."""
    from django.contrib.staticfiles import finders
    full_root = os.path.join(settings.STATIC_ROOT, path)
    if os.path.isfile(full_root):
        return serve(request, path, document_root=settings.STATIC_ROOT)
    found = finders.find(path)  # STATICFILES_DIRS + app static folders (safe against ../ paths)
    if not found or not os.path.isfile(found):
        raise Http404('static file not found')
    return serve(request, os.path.basename(found), document_root=os.path.dirname(found))


urlpatterns = [
    # Bootstrap / icons served from our own domain (CDN blocked on some ISPs). Only whitelisted files.
    path('static/cdn/<path:asset>', cdn_proxy.cdn_asset, name='cdn_asset'),

    # PWA: own manifest + service worker (keep FIRST, always public)

    # Play Store (TWA) verification, keep public
    path('.well-known/assetlinks.json', assetlinks, name='assetlinks'),

    # Admin Panel
    path('admin/', admin.site.urls),

    # Frontend (All app URLs)
    path('', include('app.urls')),

    # CEO Module
    path('ceo/', include('ceo_module.urls')),

    # Progressive Web App (PWA) URLs
    path('', include('pwa.urls')),

    # Redirect /accounts/login/ to /login/
    path('accounts/login/', lambda request: redirect('/login/')),

    # GET logout redirect (Django 5.x fix)
    path('accounts/logout/', lambda request: redirect('/logout-redirect/')),
    path('logout-redirect/', lambda request: redirect('/login/'), name='logout_redirect'),
]

# Force-serve media and static files in CI/CD Runner & Cloudflare Tunnel
urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    re_path(r'^static/(?P<path>.*)$', serve_static_any),
]
=======
from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.shortcuts import redirect
from django.views.static import serve

# Custom Handlers
handler404 = 'app.views.custom_page_not_found'
handler500 = 'app.views.custom_server_error'

urlpatterns = [
    # Admin Panel
    path('admin/', admin.site.urls),
    
    # Frontend (All app URLs)
    path('', include('app.urls')),
    
    # CEO Module
    path('ceo/', include('ceo_module.urls')),
    
    # Progressive Web App (PWA) URLs
    path('', include('pwa.urls')),
    
    # Redirect /accounts/login/ to /login/
    path('accounts/login/', lambda request: redirect('/login/')),
    
    # GET logout redirect (Django 5.x fix)
    path('accounts/logout/', lambda request: redirect('/logout-redirect/')),
    path('logout-redirect/', lambda request: redirect('/login/'), name='logout_redirect'),
]

# Force-serve media and static files in CI/CD Runner & Cloudflare Tunnel
urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    re_path(r'^static/(?P<path>.*)$', serve, {'document_root': settings.STATIC_ROOT}),
]
>>>>>>> a32b738 (MH)
