"""URLs: Customer storefront (mart, stores, info pages).

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from ..customer import views_customer_portal
from ..customer import views_info_pages
from app.customer import views_customer_auth
from app.customer import views_mart
from app.customer import views_stores

urlpatterns = [
     
     path('shop/', views_customer_portal.shop_home, name='shop_home'),
     path('shop/product/<int:pk>/', views_customer_portal.product_detail, name='shop_product_detail'),
     path('shop/mart/', views_mart.mart_home, name='mart_home'),
     path('shop/mart/substitution/', views_mart.mart_substitution, name='mart_substitution'),
     path('shop/stores/', views_stores.store_list, name='store_list'),
     path('shop/stores/<int:pk>/', views_stores.store_detail, name='store_detail'),
     path('shop/cart/', views_customer_portal.cart_view, name='cart_view'),
     path('shop/cart/add/', views_customer_portal.add_to_cart, name='add_to_cart'),
     path('shop/cart/update/', views_customer_portal.update_cart, name='update_cart'),
     path('shop/cart/remove/<str:product_id>/', views_customer_portal.remove_from_cart, name='remove_from_cart'),
     path('shop/checkout/', views_customer_portal.checkout, name='checkout'),
     path('shop/place-order/', views_customer_portal.place_order, name='place_order'),
     path('shop/place-guest-order/', views_customer_portal.place_guest_order, name='place_guest_order'),
     path('shop/track/', views_customer_portal.track_order, name='track_order'),
     path('shop/api/cart-count/', views_customer_portal.get_cart_count, name='get_cart_count'),

     # ---- Support & trust pages ----
     path('shop/faq/', views_info_pages.faq, name='shop_faq'),
     path('shop/help/', views_info_pages.help_center, name='shop_help'),
     path('shop/app/download/', views_info_pages.shop_app_download, name='shop_app_download'),
     path('shop/about/', views_info_pages.about_us, name='shop_about'),
     path('shop/terms/', views_info_pages.terms, name='shop_terms'),
     path('shop/privacy/', views_info_pages.privacy, name='shop_privacy'),
     path('shop/returns/', views_info_pages.return_policy, name='shop_returns'),
     path('shop/register/', views_customer_auth.customer_register, name='customer_register'),
     path('shop/r/<str:code>/', views_customer_auth.referral_landing, name='referral_landing'),
]
