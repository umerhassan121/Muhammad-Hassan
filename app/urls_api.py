"""JSON API routes for the Flutter apps (customer_app, vendor_app, rider_app).

Merged from Prfinal (B) in Step 6. Included from app/urls.py at the end, so no existing A route is touched.
Paths: api/customer/..., api/vendor/..., api/rider/...  (134 routes)
"""
from django.urls import path

from .customer import (
    views_customer_account,
    views_customer_api,
    views_customer_cart,
    views_customer_checkout,
    views_customer_coupons,
    views_customer_extras_api,
    views_guest_order,
    views_customer_favorites,
    views_customer_home,
    views_customer_notifications,
    views_customer_options_api,
    views_customer_orders,
    views_customer_products,
    views_customer_repeat_api,
    views_customer_reviews,
    views_customer_stores,
    views_customer_track,
    views_customer_wallet_api,
    views_rider_api,
    views_vendor_api,
)

urlpatterns = []

# --- views_rider_api: 17 routes ---
urlpatterns += [
    path('api/rider/login/', views_rider_api.api_login, name='rider_api_login'),
    path('api/rider/logout/', views_rider_api.api_logout, name='rider_api_logout'),
    path('api/rider/push-token/', views_rider_api.api_push_token, name='rider_api_push_token'),
    path('api/rider/me/', views_rider_api.api_me, name='rider_api_me'),
    path('api/rider/online/', views_rider_api.api_online, name='rider_api_online'),
    path('api/rider/orders/', views_rider_api.api_orders, name='rider_api_orders'),
    path('api/rider/orders/<int:pk>/accept/', views_rider_api.api_accept, name='rider_api_accept'),
    path('api/rider/orders/<int:pk>/decline/', views_rider_api.api_decline, name='rider_api_decline'),
    path('api/rider/orders/<int:pk>/', views_rider_api.api_order_detail, name='rider_api_order_detail'),
    path('api/rider/orders/<int:pk>/<str:action>/', views_rider_api.api_order_action, name='rider_api_action'),
    path('api/rider/location/', views_rider_api.api_location, name='rider_api_location'),
    path('api/rider/dashboard/', views_rider_api.api_dashboard, name='rider_api_dashboard'),
    path('api/rider/history/', views_rider_api.api_history, name='rider_api_history'),
    path('api/rider/profile/', views_rider_api.api_profile, name='rider_api_profile'),
    path('api/rider/password/', views_rider_api.api_password, name='rider_api_password'),
    path('api/rider/wallet/', views_rider_api.api_wallet, name='rider_api_wallet'),
    path('api/rider/cash/handover/', views_rider_api.api_cash_handover, name='rider_api_cash_handover'),
    path('api/rider/cash/handovers/', views_rider_api.api_handovers, name='rider_api_handovers'),
]

# --- views_customer_api: 9 routes ---
urlpatterns += [
    path('api/customer/register/', views_customer_api.api_register, name='customer_api_register'),
    path('api/customer/login/', views_customer_api.api_login, name='customer_api_login'),
    path('api/customer/logout/', views_customer_api.api_logout, name='customer_api_logout'),
    path('api/customer/me/', views_customer_api.api_me, name='customer_api_me'),
    path('api/customer/push-token/', views_customer_api.api_push_token, name='customer_api_push_token'),
    path('api/customer/otp/send/', views_customer_api.api_otp_send, name='customer_api_otp_send'),
    path('api/customer/otp/verify/', views_customer_api.api_otp_verify, name='customer_api_otp_verify'),
    path('api/customer/forgot-password/', views_customer_api.api_forgot_password, name='customer_api_forgot_password'),
    path('api/customer/reset-password/', views_customer_api.api_reset_password, name='customer_api_reset_password'),
]

# --- views_customer_home: 4 routes ---
urlpatterns += [
    path('api/customer/home/', views_customer_home.api_home, name='customer_api_home'),
    path('api/customer/areas/', views_customer_home.api_areas, name='customer_api_areas'),
    path('api/customer/area/', views_customer_home.api_area_set, name='customer_api_area_set'),
    path('api/customer/location/', views_customer_home.api_location, name='customer_api_location'),
]

# --- views_customer_stores: 2 routes ---
urlpatterns += [
    path('api/customer/stores/', views_customer_stores.api_stores, name='customer_api_stores'),
    path('api/customer/stores/<int:pk>/', views_customer_stores.api_store_detail, name='customer_api_store_detail'),
]

# --- views_customer_products: 3 routes ---
urlpatterns += [
    path('api/customer/products/', views_customer_products.api_products, name='customer_api_products'),
    path('api/customer/products/<int:pk>/', views_customer_products.api_product_detail, name='customer_api_product_detail'),
    path('api/customer/products/<int:pk>/options/', views_customer_options_api.api_product_options, name='customer_api_product_options'),
    path('api/customer/search/suggest/', views_customer_products.api_suggest, name='customer_api_suggest'),
]

# --- views_customer_cart: 9 routes ---
urlpatterns += [
    path('api/customer/cart/', views_customer_cart.api_cart, name='customer_api_cart'),
    path('api/customer/cart/count/', views_customer_cart.api_cart_count, name='customer_api_cart_count'),
    path('api/customer/cart/add/', views_customer_cart.api_cart_add, name='customer_api_cart_add'),
    path('api/customer/cart/update/', views_customer_cart.api_cart_update, name='customer_api_cart_update'),
    path('api/customer/cart/remove/', views_customer_cart.api_cart_remove, name='customer_api_cart_remove'),
    path('api/customer/cart/clear/', views_customer_cart.api_cart_clear, name='customer_api_cart_clear'),
    path('api/customer/cart/ack/', views_customer_cart.api_cart_ack, name='customer_api_cart_ack'),
    path('api/customer/cart/merge/', views_customer_cart.api_cart_merge, name='customer_api_cart_merge'),
    path('api/customer/cart/preview/', views_customer_cart.api_cart_preview, name='customer_api_cart_preview'),
]

# --- views_customer_checkout: 4 routes  ---
urlpatterns += [
    path('api/customer/checkout/', views_customer_checkout.api_checkout, name='customer_api_checkout'),
    path('api/customer/coupon/apply/', views_customer_checkout.api_coupon_apply, name='customer_api_coupon_apply'),
    path('api/customer/coupon/remove/', views_customer_checkout.api_coupon_remove, name='customer_api_coupon_remove'),
    path('api/customer/orders/place/', views_customer_checkout.api_place_order, name='customer_api_order_place'),
]

# --- views_customer_orders: 5 routes ---
urlpatterns += [
    path('api/customer/orders/', views_customer_orders.api_orders, name='customer_api_orders'),
    path('api/customer/orders/<int:pk>/', views_customer_orders.api_order_detail, name='customer_api_order_detail'),
    path('api/customer/orders/<int:pk>/extras/', views_customer_extras_api.api_order_extras, name='customer_api_order_extras'),
    path('api/customer/orders/<int:pk>/cancel/', views_customer_orders.api_order_cancel, name='customer_api_order_cancel'),
    path('api/customer/orders/<int:pk>/reorder/', views_customer_orders.api_order_reorder, name='customer_api_order_reorder'),
    path('api/customer/orders/<int:pk>/address/', views_customer_orders.api_order_address, name='customer_api_order_address'),
]

# --- views_customer_track: 4 routes ---
urlpatterns += [
    path('api/customer/orders/<int:pk>/track/', views_customer_track.api_order_track, name='customer_api_order_track'),
    path('api/customer/orders/<int:pk>/chat/', views_customer_track.api_order_chat, name='customer_api_order_chat'),
    path('api/customer/orders/<int:pk>/chat/send/', views_customer_track.api_order_chat_send, name='customer_api_order_chat_send'),
    path('api/customer/chat/unread/', views_customer_track.api_chat_unread, name='customer_api_chat_unread'),
]

# --- views_customer_favorites: 2 routes ---
urlpatterns += [
    path('api/customer/wishlist/', views_customer_favorites.api_wishlist, name='customer_api_wishlist'),
    path('api/customer/favorites/stores/', views_customer_favorites.api_favorite_stores, name='customer_api_favorite_stores'),
]

# --- views_customer_coupons: 2 routes ---
urlpatterns += [
    path('api/customer/coupons/', views_customer_coupons.api_coupons, name='customer_api_coupons'),
    path('api/customer/offers/', views_customer_coupons.api_offers, name='customer_api_offers'),
]

# --- views_customer_reviews: 2 routes ---
urlpatterns += [
    path('api/customer/orders/<int:pk>/rate/', views_customer_reviews.api_order_rate, name='customer_api_order_rate'),
    path('api/customer/stores/<int:pk>/reviews/', views_customer_reviews.api_store_reviews, name='customer_api_store_reviews'),
]

# --- views_customer_account: 6 routes ---
urlpatterns += [
    path('api/customer/wallet/', views_customer_wallet_api.api_wallet, name='customer_api_wallet'),
    path('api/customer/repeat/', views_customer_repeat_api.api_repeat, name='customer_api_repeat'),
    path('api/customer/profile/', views_customer_account.api_profile, name='customer_api_profile'),
    path('api/customer/addresses/', views_customer_account.api_addresses, name='customer_api_addresses'),
    path('api/customer/addresses/<int:pk>/', views_customer_account.api_address_detail, name='customer_api_address_detail'),
    path('api/customer/addresses/<int:pk>/default/', views_customer_account.api_address_default, name='customer_api_address_default'),
    path('api/customer/password/', views_customer_account.api_password, name='customer_api_password'),
    path('api/customer/delete-account/', views_customer_account.api_delete_account, name='customer_api_delete_account'),
]

# --- views_customer_notifications: 6 routes ---
urlpatterns += [
    path('api/customer/notifications/', views_customer_notifications.api_notifications, name='customer_api_notifications'),
    path('api/customer/notifications/unread/', views_customer_notifications.api_notifications_unread, name='customer_api_notifications_unread'),
    path('api/customer/notifications/read/', views_customer_notifications.api_notifications_read, name='customer_api_notifications_read'),
    path('api/customer/notifications/read-all/', views_customer_notifications.api_notifications_read_all, name='customer_api_notifications_read_all'),
    path('api/customer/notifications/prefs/', views_customer_notifications.api_notification_prefs, name='customer_api_notification_prefs'),
    path('api/customer/support/', views_customer_notifications.api_support, name='customer_api_support'),
]

# --- views_guest_order: guest checkout (bina login order + tracking link) ---
urlpatterns += [
    path('api/customer/guest/otp/send/', views_guest_order.api_guest_otp_send, name='customer_api_guest_otp_send'),
    path('api/customer/guest/otp/verify/', views_guest_order.api_guest_otp_verify, name='customer_api_guest_otp_verify'),
    path('api/customer/guest/order/', views_guest_order.api_guest_order, name='customer_api_guest_order'),
    path('api/customer/guest/track/<str:token>/', views_guest_order.api_guest_track, name='customer_api_guest_track'),
    path('shop/track/g/<str:token>/', views_guest_order.guest_track_page, name='guest_track_page'),
]

# --- views_vendor_api: 64 routes  ---
urlpatterns += [
    path('api/vendor/login/', views_vendor_api.api_login, name='vendor_api_login'),
    path('api/vendor/logout/', views_vendor_api.api_logout, name='vendor_api_logout'),
    path('api/vendor/me/', views_vendor_api.api_me, name='vendor_api_me'),
    path('api/vendor/push-token/', views_vendor_api.api_push_token, name='vendor_api_push_token'),
    path('api/vendor/dashboard/', views_vendor_api.api_dashboard, name='vendor_api_dashboard'),
    path('api/vendor/store/open/', views_vendor_api.api_store_open, name='vendor_api_store_open'),
    path('api/vendor/orders/', views_vendor_api.api_orders, name='vendor_api_orders'),
    path('api/vendor/orders/poll/', views_vendor_api.api_orders_poll, name='vendor_api_orders_poll'),
    path('api/vendor/orders/<int:pk>/', views_vendor_api.api_order_detail, name='vendor_api_order_detail'),
    path('api/vendor/orders/<int:pk>/track/', views_vendor_api.api_order_track, name='vendor_api_order_track'),
    path('api/vendor/orders/<int:pk>/assign-rider/', views_vendor_api.api_assign_rider, name='vendor_api_assign_rider'),
    path('api/vendor/schedule/', views_vendor_api.api_item_schedule, name='vendor_api_item_schedule'),
    path('api/vendor/menu-quality/', views_vendor_api.api_menu_quality, name='vendor_api_menu_quality'),
    path('api/vendor/products/<int:pk>/options/', views_vendor_api.api_product_options, name='vendor_api_product_options'),
    path('api/vendor/documents/', views_vendor_api.api_documents, name='vendor_api_documents'),
    path('api/vendor/documents/<int:pk>/file/', views_vendor_api.api_document_file, name='vendor_api_document_file'),
    path('api/vendor/branches/', views_vendor_api.api_branches, name='vendor_api_branches'),
    path('api/vendor/staff/', views_vendor_api.api_staff, name='vendor_api_staff'),
    path('api/vendor/customers/create/', views_vendor_api.api_customer_create, name='vendor_api_customer_create'),
    path('api/vendor/customers/resend-link/', views_vendor_api.api_customer_resend_link, name='vendor_api_customer_resend_link'),
    path('api/vendor/customers/reset-password/', views_vendor_api.api_customer_reset_password, name='vendor_api_customer_reset_password'),
    path('api/vendor/support/', views_vendor_api.api_support, name='vendor_api_support'),
    path('api/vendor/support/<int:pk>/', views_vendor_api.api_support_detail, name='vendor_api_support_detail'),
    path('api/vendor/disputes/', views_vendor_api.api_disputes, name='vendor_api_disputes'),
    path('api/vendor/disputes/<int:pk>/', views_vendor_api.api_dispute_detail, name='vendor_api_dispute_detail'),
    path('api/vendor/orders/<int:pk>/items/', views_vendor_api.api_order_items, name='vendor_api_order_items'),
    path('api/vendor/orders/<int:pk>/big-vehicle/', views_vendor_api.api_big_vehicle, name='vendor_api_big_vehicle'),
    path('api/vendor/pause/', views_vendor_api.api_pause, name='vendor_api_pause'),
    path('api/vendor/deals/', views_vendor_api.api_deals, name='vendor_api_deals'),
    path('api/vendor/deals/<int:pk>/end/', views_vendor_api.api_deal_end, name='vendor_api_deal_end'),
    path('api/vendor/promote/', views_vendor_api.api_promote, name='vendor_api_promote'),
    path('api/vendor/performance/', views_vendor_api.api_performance, name='vendor_api_performance'),
    path('api/vendor/payouts/', views_vendor_api.api_payouts, name='vendor_api_payouts'),
    path('api/vendor/statements/', views_vendor_api.api_statements, name='vendor_api_statements'),
    path('api/vendor/statements/pdf/', views_vendor_api.api_statement_pdf, name='vendor_api_statement_pdf'),
    path('api/vendor/orders/<int:pk>/<str:action>/', views_vendor_api.api_order_action, name='vendor_api_order_action'),
    path('api/vendor/products/', views_vendor_api.api_products, name='vendor_api_products'),
    path('api/vendor/products/quick-update/', views_vendor_api.api_products_quick_update, name='vendor_api_products_quick_update'),
    path('api/vendor/products/<int:pk>/toggle/', views_vendor_api.api_product_toggle, name='vendor_api_product_toggle'),
    path('api/vendor/products/form-data/', views_vendor_api.api_product_form_data, name='vendor_api_product_form_data'),
    path('api/vendor/products/<int:pk>/', views_vendor_api.api_product_edit, name='vendor_api_product_edit'),
    path('api/vendor/masters/<str:kind>/', views_vendor_api.api_create_master, name='vendor_api_create_master'),
    path('api/vendor/stock/', views_vendor_api.api_stock, name='vendor_api_stock'),
    path('api/vendor/stock/adjust/', views_vendor_api.api_stock_adjust, name='vendor_api_stock_adjust'),
    path('api/vendor/stock/threshold/', views_vendor_api.api_stock_threshold, name='vendor_api_stock_threshold'),
    path('api/vendor/stock/history/', views_vendor_api.api_stock_history, name='vendor_api_stock_history'),
    path('api/vendor/sales/', views_vendor_api.api_sales, name='vendor_api_sales'),
    path('api/vendor/sales/statement/', views_vendor_api.api_sales_statement, name='vendor_api_sales_statement'),
    path('api/vendor/sales/orders/', views_vendor_api.api_sales_orders, name='vendor_api_sales_orders'),
    path('api/vendor/sales/export/', views_vendor_api.api_sales_export, name='vendor_api_sales_export'),
    path('api/vendor/counter/products/', views_vendor_api.api_counter_products, name='vendor_api_counter_products'),
    path('api/vendor/returns/sale/', views_vendor_api.api_sale_returns, name='vendor_api_sale_returns'),
    path('api/vendor/returns/purchase/', views_vendor_api.api_purchase_returns, name='vendor_api_purchase_returns'),
    path('api/vendor/counter/sales/', views_vendor_api.api_counter_sales, name='vendor_api_counter_sales'),
    path('api/vendor/counter/sales/<int:pk>/cancel/', views_vendor_api.api_counter_sale_cancel, name='vendor_api_counter_sale_cancel'),
    path('api/vendor/counter/customers/', views_vendor_api.api_counter_customers, name='vendor_api_counter_customers'),
    path('api/vendor/counter/customers/<int:pk>/pay/', views_vendor_api.api_counter_customer_pay, name='vendor_api_counter_customer_pay'),
    path('api/vendor/rider-cash/', views_vendor_api.api_rider_cash, name='vendor_api_rider_cash'),
    path('api/vendor/rider-cash/<int:pk>/<str:action>/', views_vendor_api.api_rider_cash_action, name='vendor_api_rider_cash_action'),
    path('api/vendor/coupons/', views_vendor_api.api_coupons, name='vendor_api_coupons'),
    path('api/vendor/coupons/<int:pk>/', views_vendor_api.api_coupon_edit, name='vendor_api_coupon_edit'),
    path('api/vendor/coupons/<int:pk>/toggle/', views_vendor_api.api_coupon_toggle, name='vendor_api_coupon_toggle'),
    path('api/vendor/coupons/<int:pk>/delete/', views_vendor_api.api_coupon_delete, name='vendor_api_coupon_delete'),
    path('api/vendor/offers/', views_vendor_api.api_offers, name='vendor_api_offers'),
    path('api/vendor/offers/products/', views_vendor_api.api_offer_products, name='vendor_api_offer_products'),
    path('api/vendor/offers/<int:pk>/', views_vendor_api.api_offer_edit, name='vendor_api_offer_edit'),
    path('api/vendor/offers/<int:pk>/toggle/', views_vendor_api.api_offer_toggle, name='vendor_api_offer_toggle'),
    path('api/vendor/offers/<int:pk>/delete/', views_vendor_api.api_offer_delete, name='vendor_api_offer_delete'),
    path('api/vendor/store/', views_vendor_api.api_store, name='vendor_api_store'),
    path('api/vendor/store/location/', views_vendor_api.api_store_location, name='vendor_api_store_location'),
    path('api/vendor/reviews/', views_vendor_api.api_reviews, name='vendor_api_reviews'),
    path('api/vendor/reviews/<int:pk>/reply/', views_vendor_api.api_review_reply, name='vendor_api_review_reply'),
    path('api/vendor/profile/', views_vendor_api.api_profile, name='vendor_api_profile'),
    path('api/vendor/password/', views_vendor_api.api_password, name='vendor_api_password'),
    path('api/vendor/account/delete/', views_vendor_api.api_account_delete, name='vendor_api_account_delete'),
    path('api/vendor/purchases/', views_vendor_api.api_purchases, name='vendor_api_purchases'),
    path('api/vendor/purchases/<int:pk>/cancel/', views_vendor_api.api_purchase_cancel, name='vendor_api_purchase_cancel'),
    path('api/vendor/purchases/pay/', views_vendor_api.api_purchase_pay, name='vendor_api_purchase_pay'),
    path('api/vendor/purchases/payments/<int:pk>/cancel/', views_vendor_api.api_purchase_pay_cancel,
         name='vendor_api_purchase_pay_cancel'),
    path('api/vendor/purchases/<int:pk>/return/', views_vendor_api.api_purchase_return,
         name='vendor_api_purchase_return'),
    path('api/vendor/suppliers/', views_vendor_api.api_supplier_save, name='vendor_api_supplier_save'),
    path('api/vendor/purchases/bill/', views_vendor_api.api_purchase_bill, name='vendor_api_purchase_bill'),
    path('api/vendor/purchases/bill/photo/', views_vendor_api.api_purchase_bill_photo,
         name='vendor_api_purchase_bill_photo'),
    path('api/vendor/purchases/bill/pdf/', views_vendor_api.api_purchase_bill_pdf, name='vendor_api_purchase_bill_pdf'),
    path('api/vendor/expenses/', views_vendor_api.api_expenses, name='vendor_api_expenses'),
    path('api/vendor/expenses/<int:pk>/cancel/', views_vendor_api.api_expense_cancel, name='vendor_api_expense_cancel'),
    path('api/vendor/profit/', views_vendor_api.api_profit, name='vendor_api_profit'),
]
