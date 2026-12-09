"""URLs: Wholesale (B2B) portal.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from ..customer import views_wholesale
from app import views_frontend

urlpatterns = [

    # ---- Wholesale (B2B) ----
    path('ajax/wholesale-price/', views_frontend.wholesale_price_lookup, name='wholesale_price_lookup'),
    path('orders/sale/<int:pk>/approve/', views_frontend.sale_order_approve, name='sale_order_approve'),
    path('orders/sale/<int:pk>/reject/', views_frontend.sale_order_reject, name='sale_order_reject'),
    path('wholesale/', views_wholesale.catalog, name='wh_catalog'),
    path('wholesale/cart/', views_wholesale.cart_view, name='wh_cart'),
    path('wholesale/cart/add/', views_wholesale.cart_add, name='wh_cart_add'),
    path('wholesale/cart/update/', views_wholesale.cart_update, name='wh_cart_update'),
    path('wholesale/cart/remove/<int:product_id>/', views_wholesale.cart_remove, name='wh_cart_remove'),
    path('wholesale/place-order/', views_wholesale.place_order, name='wh_place_order'),
    path('wholesale/order-sent/<int:order_id>/', views_wholesale.order_sent, name='wh_order_sent'),
    path('wholesale/orders/', views_wholesale.my_orders, name='wh_my_orders'),
    path('wholesale/orders/<int:order_id>/', views_wholesale.order_detail, name='wh_order_detail'),
]
