"""URLs: Reorder, checkout, order chat, push, delivery, order tracking.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from ..customer import views_customer_portal
from ..customer import views_delivery
from ..customer import views_order_tracking
from app import views_frontend
from app.customer import push_actions
from app.customer import views_customer_auth
from app.customer import views_order_chat
from app.customer import views_push
from app.customer import views_reorder
from app.customer import views_repeat
from app.customer import views_schedule

urlpatterns = [
     path('shop/order/<int:order_id>/reorder/', views_reorder.reorder, name='reorder'),
     path('shop/repeat/', views_repeat.repeat_plans_page, name='repeat_plans'),
     path('shop/order/<int:order_id>/repeat/', views_repeat.repeat_plan_create, name='repeat_plan_create'),
     path('shop/repeat/<int:pk>/toggle/', views_repeat.repeat_plan_toggle, name='repeat_plan_toggle'),
     path('shop/repeat/<int:pk>/delete/', views_repeat.repeat_plan_delete, name='repeat_plan_delete'),
     path('shop/repeat/<int:pk>/run/', views_repeat.repeat_plan_run, name='repeat_plan_run'),
     path('customers/<int:pk>/', views_frontend.customer_ledger, name='customer_detail'),
     path('shop/send-order-otp/', views_customer_auth.send_order_otp, name='send_order_otp'),
     path('shop/verify-order-otp/', views_customer_auth.verify_order_otp, name='verify_order_otp'),
     path('shop/verify-otp-later/', views_customer_auth.verify_otp_later, name='verify_otp_later'),
     
    path('shop/order-success/<int:order_id>/', views_customer_portal.order_success_page, name='order_success_page'),
    path('shop/place-order-direct/', views_customer_auth.place_order_direct, name='place_order_direct'),
    path('shop/save-payment-method/', views_customer_auth.save_payment_method, name='save_payment_method'),
    path('shop/order-success/<int:order_id>/', views_customer_portal.order_success_page, name='order_success_page'),
    path('shop/api/live-visitors/', views_customer_portal.get_live_visitors, name='get_live_visitors'),
    path('products/<int:pk>/set-discount/', views_frontend.product_set_discount, name='product_set_discount'),
    path('batches/<int:pk>/sale-report/', views_frontend.batch_sale_report, name='batch_sale_report'),
    path('shop/api/otp-remaining/', views_customer_portal.get_otp_remaining_api, name='get_otp_remaining_api'),
    path('shop/buy-now/<int:product_id>/', views_customer_portal.buy_now, name='buy_now'),
    path('shop/update-address/', views_customer_portal.update_delivery_address, name='update_delivery_address'),
    path('shop/order/<int:order_id>/address/', views_customer_portal.change_order_address, name='change_order_address'),
    path('shop/order-chat/unread/', views_order_chat.order_chat_unread, name='order_chat_unread'),
    path('shop/order-chat/<int:order_id>/<str:channel>/messages/', views_order_chat.order_chat_messages, name='order_chat_messages'),
    path('shop/order-chat/<int:order_id>/<str:channel>/send/', views_order_chat.order_chat_send, name='order_chat_send'),
    path('shop/chat/send/', views_customer_portal.chat_send_message, name='chat_send'),
    path('shop/chat/messages/', views_customer_portal.chat_get_messages, name='chat_get_messages'),
    path('shop/chat/typing/', views_customer_portal.chat_typing, name='chat_typing'),
    path('shop/chat/unread/', views_customer_portal.chat_unread_count, name='chat_unread'),
    path('shop/chat/close/', views_customer_portal.chat_close, name='chat_close'),
    path('admin-chat/', views_frontend.admin_chat_panel, name='admin_chat_panel'),
    path('admin-chat/<int:pk>/', views_frontend.admin_chat_detail, name='admin_chat_detail'),
    path('admin-chat/send/', views_frontend.admin_chat_send, name='admin_chat_send'),
    path('shop/chat/new/', views_customer_portal.chat_new, name='chat_new'),
    path('admin-chat/<int:pk>/messages/', views_frontend.admin_chat_messages_api, name='admin_chat_messages_api'),
    path('admin-chat/typing/', views_frontend.admin_chat_typing, name='admin_chat_typing'),
    path('admin-chat/<int:pk>/close/', views_frontend.admin_chat_close, name='admin_chat_close'),
    path('admin-chat/<int:pk>/reopen/', views_frontend.admin_chat_reopen, name='admin_chat_reopen'),
    path('admin-chat/stats/', views_frontend.admin_chat_stats_api, name='admin_chat_stats_api'),
    path('shop/set-delivery-type/', views_customer_portal.set_delivery_type, name='set_delivery_type'),
    path('shop/set-schedule/', views_schedule.set_schedule, name='set_schedule'),
    path('shop/push-sw.js', views_push.push_service_worker, name='push_service_worker'),
    path('shop/push/key/', views_push.push_public_key, name='push_public_key'),
    path('shop/push/subscribe/', views_push.push_subscribe, name='push_subscribe'),
    path('shop/push/badge/', views_push.push_badge, name='push_badge'),
    path('shop/push/action/', push_actions.push_action, name='push_action'),
    path('shop/push/unsubscribe/', views_push.push_unsubscribe, name='push_unsubscribe'),
    path('shop/push/fcm/register/', views_push.fcm_register, name='fcm_register'),
    path('shop/push/fcm/unregister/', views_push.fcm_unregister, name='fcm_unregister'),
    path('shop/set-area/', views_customer_portal.set_delivery_area, name='set_delivery_area'),
    path('settings/delivery/', views_delivery.delivery_settings_view, name='delivery_settings_view'),
    path('settings/delivery/toggle/', views_delivery.delivery_settings_toggle, name='delivery_settings_toggle'),
    path('settings/delivery/reset/', views_delivery.delivery_settings_reset, name='delivery_settings_reset'),
    path('order-tracking/', 
     views_order_tracking.order_tracking_panel, 
     name='order_tracking_panel'),
     path('order-tracking/<int:order_id>/', 
     views_order_tracking.order_tracking_detail, 
     name='order_tracking_detail'),
     path('order-tracking/<int:order_id>/set-delivery/', 
     views_order_tracking.order_set_delivery_type, 
     name='order_set_delivery_type'),
     path('order-tracking/<int:order_id>/assign-rider/', 
     views_order_tracking.order_assign_rider, 
     name='order_assign_rider'),
     path('order-tracking/<int:order_id>/update-status/', 
     views_order_tracking.order_update_status, 
     name='order_update_status'),
     path('order-tracking/<int:order_id>/timeline/', 
     views_order_tracking.order_tracking_timeline, 
     name='order_tracking_timeline'),
     path('track-order/', 
     views_order_tracking.track_order_public, 
     name='track_order_public'),
     path('my-order/<int:order_id>/tracking/', 
     views_order_tracking.customer_order_tracking, 
     name='customer_order_tracking'),
]
