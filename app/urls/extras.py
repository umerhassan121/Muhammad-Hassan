"""URLs: Shop traffic, account deletion, extras, location, coupons.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from ..customer import shop_traffic_views
from ..customer import views_customer_portal
from app.customer import views_account_deletion
from app.customer import views_extras
from app.customer import views_location
from app.customer import views_my_coupons
from app.customer import views_vendor_coupons
from app.customer import views_vendor_portal
from app.customer import views_vendor_tools
from app.views_frontend.purchase import coupons as admin_coupons

urlpatterns = [
     path('shop/banner/<int:pk>/go/', shop_traffic_views.banner_click, name='shop_banner_click'),
     # --- Vendor tools: location verify, analytics, quick update, rider cash, review reply
     path('shop/vendor/location/', views_vendor_portal.vendor_location_verify, name='vendor_location_verify'),
     path('shop/vendor/analytics/', views_vendor_tools.vendor_analytics, name='vendor_analytics'),
     path('shop/vendor/analytics/export/', views_vendor_tools.vendor_analytics_export, name='vendor_analytics_export'),
     path('shop/vendor/quick-update/', views_vendor_tools.vendor_quick_update, name='vendor_quick_update'),
     path('shop/vendor/rider-cash/', views_vendor_portal.vendor_rider_cash, name='vendor_rider_cash'),
     path('shop/vendor/rider-cash/<int:pk>/<str:action>/', views_vendor_portal.vendor_rider_cash_action, name='vendor_rider_cash_action'),
     path('shop/vendor/account/delete/', views_account_deletion.delete_account_vendor, name='delete_account_vendor'),
     # --- Account deletion + privacy policy (Play Store requirement)
     path('shop/rider/account/delete/', views_account_deletion.delete_account_rider, name='delete_account_rider'),
     path('privacy-policy/', views_account_deletion.privacy_policy, name='privacy_policy'),
     path('delete-account/', views_account_deletion.delete_account_info, name='delete_account_info'),
     # --- Customer: live order location, favorite stores, location
     path('shop/order/<int:order_id>/live/', views_customer_portal.order_live_location, name='order_live_location'),
     path('shop/favorite-stores/', views_extras.favorite_stores_view, name='favorite_stores_view'),
     path('shop/favorite-stores/toggle/<int:pk>/', views_extras.store_favorite_toggle, name='store_favorite_toggle'),
     path('shop/set-location/', views_location.set_customer_location, name='set_customer_location'),
     path('shop/clear-location/', views_location.clear_customer_location, name='clear_customer_location'),

     # --- Admin coupons
     path('vendors/coupons/', admin_coupons.coupon_list, name='coupon_list'),
     path('vendors/coupons/add/', admin_coupons.coupon_form, name='coupon_create'),
     path('vendors/coupons/<int:pk>/edit/', admin_coupons.coupon_form, name='coupon_edit'),
     path('vendors/coupons/<int:pk>/toggle/', admin_coupons.coupon_toggle, name='coupon_toggle'),
     path('vendors/coupons/<int:pk>/delete/', admin_coupons.coupon_delete, name='coupon_delete'),
     path('shop/my-coupons/', views_my_coupons.my_coupons, name='my_coupons'),
     # --- Vendor coupons (web)
     path('shop/vendor/coupons/', views_vendor_coupons.vendor_coupons, name='vendor_coupons'),
     path('shop/vendor/coupons/<int:pk>/toggle/', views_vendor_coupons.vendor_coupon_toggle, name='vendor_coupon_toggle'),
     path('shop/vendor/coupons/<int:pk>/delete/', views_vendor_coupons.vendor_coupon_delete, name='vendor_coupon_delete'),
]
