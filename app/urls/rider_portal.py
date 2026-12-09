"""URLs: Rider portal.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app.customer import views_dispatch
from app.customer import views_live_tracking
from app.customer import views_rider_nav
from app.customer import views_rider_onboarding
from app.customer import views_rider_password_reset
from app.customer import views_rider_payouts
from app.customer import views_rider_peak
from app.customer import views_rider_portal
from app.customer import views_rider_returns
from app.customer import views_rider_sos
from app.customer import views_rider_support
from app.customer import views_vendor_portal

urlpatterns = [
     # ---- Rider portal (Talabat jaisa rider) ----
     path('shop/rider/login/', views_rider_portal.rider_login, name='rider_login'),
     path('shop/rider/forgot-password/', views_rider_password_reset.rider_forgot_password, name='rider_forgot_password'),
     path('shop/rider/reset-password/', views_rider_password_reset.rider_reset_password, name='rider_reset_password'),
     path('shop/rider/logout/', views_rider_portal.rider_logout, name='rider_logout'),
     path('shop/rider/register/', views_rider_portal.rider_register, name='rider_register'),
     path('shop/rider/', views_rider_portal.rider_home, name='rider_home'),
     path('shop/rider/history/', views_rider_portal.rider_history, name='rider_history'),
     path('shop/rider/earnings/', views_rider_portal.rider_earnings, name='rider_earnings'),
     path('shop/rider/payout/request/', views_rider_payouts.rider_payout_request, name='rider_payout_request'),
     path('shop/rider/payout/<int:pk>/cancel/', views_rider_payouts.rider_payout_cancel, name='rider_payout_cancel'),
     path('shop/rider/settings/', views_rider_portal.rider_settings, name='rider_settings'),
     path('shop/rider/test-push/', views_rider_portal.rider_test_push, name='rider_test_push'),
     path('shop/rider/hotspots/', views_rider_portal.rider_hotspots, name='rider_hotspots'),
     path('shop/rider/documents/', views_rider_onboarding.rider_documents, name='rider_documents'),
     path('shop/rider/documents/<int:pk>/file/', views_rider_onboarding.rider_document_file, name='rider_document_file'),
     path('shop/rider/shifts/', views_rider_onboarding.rider_shifts, name='rider_shifts'),
     path('shop/rider/shifts/<int:pk>/book/', views_rider_onboarding.rider_shift_book, name='rider_shift_book'),
     path('shop/rider/shifts/<int:pk>/cancel/', views_rider_onboarding.rider_shift_cancel, name='rider_shift_cancel'),
     path('shop/rider/support/', views_rider_support.rider_support, name='rider_support'),
     path('shop/rider/api/support/messages/', views_rider_support.rider_support_messages, name='rider_support_messages'),
     path('shop/rider/api/support/send/', views_rider_support.rider_support_send, name='rider_support_send'),
     path('shop/rider/manage/support/', views_rider_support.rider_support_inbox, name='rider_support_inbox'),
     path('shop/rider/manage/support/<int:pk>/', views_rider_support.rider_support_thread, name='rider_support_thread'),
     path('shop/rider/manage/support/<int:pk>/messages/', views_rider_support.rider_support_thread_messages, name='rider_support_thread_messages'),
     path('shop/rider/manage/support/<int:pk>/send/', views_rider_support.rider_support_thread_send, name='rider_support_thread_send'),
     path('shop/rider/manage/returns/', views_rider_returns.rider_returns_admin, name='rider_returns_admin'),
     path('shop/rider/manage/sos/', views_rider_sos.rider_sos_admin, name='rider_sos_admin'),
     path('shop/rider/manage/peak/', views_rider_peak.rider_peak_admin, name='rider_peak_admin'),
     path('shop/rider/sos/', views_rider_sos.rider_sos_send, name='rider_sos_send'),
     path('shop/order/<int:order_id>/rider-ready/', views_rider_returns.customer_ready_for_rider, name='customer_ready_for_rider'),
     path('shop/rider/manage/shifts/', views_rider_onboarding.rider_shift_admin, name='rider_shift_admin'),
     path('shop/rider/manage/<int:pk>/review/', views_rider_onboarding.rider_review, name='rider_review'),
     path('shop/rider/online/', views_rider_portal.rider_toggle_online, name='rider_toggle_online'),
     path('shop/rider/api/poll/', views_rider_portal.rider_poll, name='rider_poll'),
     path('shop/rider/api/location/', views_live_tracking.rider_location_update, name='rider_location_update'),
     path('shop/rider/navigate/<int:pk>/', views_rider_nav.rider_navigate, name='rider_navigate'),
     path('shop/rider/navigate/<int:pk>/route/', views_rider_nav.rider_nav_route, name='rider_nav_route'),
     path('shop/rider/navigate/batch/', views_rider_nav.rider_batch_navigate, name='rider_batch_navigate'),
     path('shop/rider/navigate/batch/route/', views_rider_nav.rider_batch_route, name='rider_batch_route'),
     path('shop/rider/navigate/batch/pickup/', views_rider_nav.rider_batch_pickup, name='rider_batch_pickup'),
     path('shop/track/live-public/', views_live_tracking.track_live_public, name='track_live_public'),
     path('shop/api/drop-location/', views_live_tracking.customer_set_drop_location, name='customer_set_drop_location'),
     path('shop/rider/decline/<int:pk>/', views_dispatch.rider_decline_order, name='rider_decline_order'),
     path('shop/vendor/api/set-location/', views_dispatch.vendor_set_location, name='vendor_set_location'),
     path('shop/track/live/<int:order_id>/', views_live_tracking.customer_rider_location, name='customer_rider_location'),
     path('shop/rider/accept/<int:pk>/', views_rider_portal.rider_accept_order, name='rider_accept_order'),
     path('shop/rider/manage/<int:pk>/', views_rider_portal.rider_detail, name='rider_detail'),
     path('shop/rider/order/<int:pk>/<str:action>/', views_rider_portal.rider_order_action, name='rider_order_action'),
     path('shop/rider/manage/', views_rider_portal.rider_manage, name='rider_manage'),
     path('shop/vendor/api/create/<str:kind>/', views_vendor_portal.vendor_create_master, name='vendor_create_master'),
]
