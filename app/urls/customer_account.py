"""URLs: Customer login, account, password reset.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from ..customer import views_customer_portal
from ..customer import views_privacy
from app.customer import views_big_vehicle
from app.customer import views_customer_auth
from app.customer import views_magic_login
from app.customer import views_password_reset
from app.customer import views_reviews
from app.customer import views_rider_portal
from app.security import views_admin_otp

urlpatterns = [

     
     path('shop/login/', views_customer_auth.customer_login, name='customer_login'),
     path('shop/magic/<str:token>/', views_magic_login.magic_login, name='customer_magic_login'),
     path('shop/forgot-password/', views_password_reset.forgot_password, name='forgot_password'),
     path('shop/reset-password/', views_password_reset.reset_password, name='reset_password'),
     
     path('shop/logout/', views_customer_auth.customer_logout, name='customer_logout'),
     path('shop/account/', views_customer_auth.my_account, name='my_account'),
     path('shop/account/delete/', views_privacy.delete_my_account, name='delete_my_account'),
     path('otp-management/', views_admin_otp.otp_management, name='otp_management'),
     path('otp-management/<int:pk>/', views_admin_otp.otp_detail, name='otp_detail'),
     path('otp-management/<int:pk>/regenerate/', views_admin_otp.otp_regenerate, name='otp_regenerate'),
     path('otp-management/quick-generate/', views_admin_otp.otp_quick_generate, name='otp_quick_generate'),
     path('shop/send-order-otp/', views_customer_auth.send_order_otp, name='send_order_otp'),
     path('shop/my-orders/', views_customer_portal.my_orders, name='my_orders'),
     path('shop/order/<int:order_id>/', views_customer_portal.order_detail_customer, name='order_detail_customer'),
     path('shop/order/<int:order_id>/cancel/', views_customer_portal.cancel_order_customer, name='cancel_order_customer'),
     path('shop/order/<int:order_id>/big-vehicle/', views_big_vehicle.big_vehicle_respond, name='big_vehicle_respond'),
     path('shop/rider/big-vehicle/<int:pk>/respond/', views_rider_portal.rider_big_vehicle_respond, name='rider_big_vehicle_respond'),
     path('shop/rider/big-vehicle/<int:pk>/delivered/', views_rider_portal.rider_big_vehicle_delivered, name='rider_big_vehicle_delivered'),
     path('shop/order/<int:order_id>/rate/', views_reviews.rate_order, name='rate_order'),
     path('shop/order/<int:order_id>/tip/', views_reviews.tip_rider, name='tip_rider'),
     path('shop/vendor/reviews/', views_reviews.vendor_reviews, name='vendor_reviews'),
     path('shop/vendor/reviews/<int:review_id>/reply/', views_reviews.vendor_reply_review, name='vendor_reply_review'),
]
