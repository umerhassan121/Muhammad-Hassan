"""URLs: Vendor portal.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app.customer import views_addresses
from app.customer import views_big_vehicle
from app.customer import views_coupons
from app.customer import views_favorites
from app.customer import views_offers
from app.customer import views_product_options
from app.customer import views_rider_portal
from app.customer import views_vendor_deals
from app.customer import views_vendor_menu
from app.customer import views_vendor_menu_quality
from app.customer import views_vendor_performance
from app.customer import views_vendor_portal
from app.customer import views_vendor_pos
from app.customer import views_vendor_tools
from app.customer import views_wallet_funds

urlpatterns = [

     # ---- Vendor portal (vendor apni products shop par list karta hai) ----
     path('shop/vendor/register/', views_vendor_portal.vendor_register, name='vendor_register'),
     path('shop/vendor/login/', views_vendor_portal.vendor_login, name='vendor_login'),
     path('shop/vendor/logout/', views_vendor_portal.vendor_logout, name='vendor_logout'),
     path('shop/vendor/', views_vendor_portal.vendor_dashboard, name='vendor_dashboard'),
     path('shop/vendor/products/add/', views_vendor_portal.vendor_product_add, name='vendor_product_add'),
     path('shop/vendor/products/<int:pk>/edit/', views_vendor_portal.vendor_product_edit, name='vendor_product_edit'),
     path('shop/vendor/products/<int:pk>/toggle/', views_vendor_portal.vendor_product_toggle, name='vendor_product_toggle'),
     path('shop/vendor/products/<int:pk>/options/', views_product_options.vendor_product_options, name='vendor_product_options'),
     path('shop/vendor/store/', views_vendor_portal.vendor_store_settings, name='vendor_store_settings'),
     path('shop/vendor/orders/', views_vendor_portal.vendor_orders, name='vendor_orders'),
     path('shop/vendor/menu/', views_vendor_menu.vendor_menu, name='vendor_menu'),
     path('shop/vendor/reports/', views_vendor_tools.vendor_reports, name='vendor_reports'),
     path('shop/vendor/performance/', views_vendor_performance.vendor_my_performance, name='vendor_my_performance'),
     path('shop/vendor/offers/', views_vendor_tools.vendor_offers, name='vendor_offers'),
     path('shop/vendor/busy/', views_vendor_tools.vendor_pause, name='vendor_pause'),
     path('shop/vendor/test-push/', views_vendor_tools.vendor_test_push, name='vendor_test_push'),
     path('shop/vendor/promote/', views_vendor_tools.vendor_promote, name='vendor_promote'),
     path('shop/vendor/deals/', views_vendor_deals.vendor_deals, name='vendor_deals'),
     path('shop/vendor/deals/<int:pk>/end/', views_vendor_deals.vendor_deal_end, name='vendor_deal_end'),
     path('shop/coupon/apply/', views_coupons.apply_coupon, name='apply_coupon'),
     path('shop/coupon/remove/', views_coupons.remove_coupon, name='remove_coupon'),
     path('shop/wallet/', views_offers.wallet_page, name='wallet_page'),
     path('shop/wallet/use/', views_offers.wallet_toggle, name='wallet_toggle'),
     path('shop/wallet/topup/', views_wallet_funds.topup_request, name='wallet_topup_request'),
     path('shop/wallet/gift/buy/', views_wallet_funds.gift_buy, name='gift_card_buy'),
     path('shop/wallet/gift/redeem/', views_wallet_funds.gift_redeem, name='gift_card_redeem'),
     path('shop/pro/', views_offers.pro_page, name='pro_page'),
     path('shop/pro/request/', views_offers.pro_request, name='pro_request'),
     path('shop/pro/wallet/', views_offers.pro_buy_wallet, name='pro_buy_wallet'),
     path('shop/wallet/points/', views_offers.loyalty_redeem, name='loyalty_redeem'),
     path('shop/favourites/', views_favorites.favorites_page, name='favorites_page'),
     path('shop/addresses/', views_addresses.my_addresses, name='my_addresses'),
     path('shop/addresses/save/', views_addresses.address_save, name='address_save'),
     path('shop/addresses/<int:pk>/default/', views_addresses.address_set_default, name='address_set_default'),
     path('shop/addresses/<int:pk>/delete/', views_addresses.address_delete, name='address_delete'),
     path('shop/favourites/store/<int:pk>/toggle/', views_favorites.favorite_store_toggle, name='favorite_store_toggle'),
     path('shop/favourites/item/<int:pk>/toggle/', views_favorites.wishlist_toggle, name='wishlist_toggle'),
     path('shop/favourites/item/<int:pk>/alert/<str:kind>/', views_favorites.wishlist_alert_toggle, name='wishlist_alert_toggle'),
     path('shop/vendor/orders/<int:pk>/receipt/', views_vendor_pos.vendor_order_receipt, name='vendor_order_receipt'),
     path('shop/vendor/orders/<int:pk>/receipt/escpos/', views_vendor_pos.vendor_order_escpos, name='vendor_order_escpos'),
     path('shop/vendor/pos/', views_vendor_pos.vendor_pos, name='vendor_pos'),
     path('shop/vendor/menu-quality/', views_vendor_menu_quality.vendor_menu_quality, name='vendor_menu_quality'),
     path('shop/vendor/pos-api/orders/', views_vendor_pos.pos_orders, name='pos_orders'),
     path('shop/vendor/pos-api/orders/<int:pk>/<str:action>/', views_vendor_pos.pos_order_action, name='pos_order_action'),
     path('shop/vendor/pos-api/menu/', views_vendor_pos.pos_menu, name='pos_menu'),
     path('shop/vendor/pos-api/menu/<int:pk>/availability/', views_vendor_pos.pos_product_availability, name='pos_product_availability'),
     path('shop/vendor/orders/<int:pk>/assign-rider/', views_rider_portal.vendor_assign_rider, name='vendor_assign_rider'),
     path('shop/vendor/orders/<int:pk>/big-vehicle/', views_big_vehicle.vendor_big_vehicle, name='vendor_big_vehicle'),
     path('shop/vendor/orders/<int:pk>/item/', views_vendor_portal.vendor_order_item, name='vendor_order_item'),
     path('shop/vendor/orders/<int:pk>/<str:action>/', views_vendor_portal.vendor_order_action, name='vendor_order_action'),
     path('shop/vendor/api/orders-poll/', views_vendor_portal.vendor_orders_poll, name='vendor_orders_poll'),
]
