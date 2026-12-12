"""URLs: Sales aur sale orders.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from django.views.generic import RedirectView
from app import views_frontend
from app.customer import views_guest_admin      # guest order admin controls

urlpatterns = [
    
    # ============================================
    # SALES
    # ============================================
    path('sales/', views_frontend.sale_list, name='sale_list'),
    path('sales/create/', RedirectView.as_view(pattern_name='pos_screen', permanent=False), name='sale_create'),  # POS-only: old Create Sale form closed
    path('sales/<int:pk>/', views_frontend.sale_detail, name='sale_detail'),
    
    # ============================================
    # SALE ORDERS
    # ============================================
    path('orders/sale/', views_frontend.sale_order_list, name='sale_order_list'),
    path('orders/sale/create/', views_frontend.sale_order_create, name='sale_order_create'),
    path('orders/sale/<int:pk>/', views_frontend.sale_order_detail, name='sale_order_detail'),
    path('orders/sale/<int:pk>/update/', views_frontend.sale_order_update, name='sale_order_update'),
    path('orders/sale/<int:pk>/guest-confirm/', views_guest_admin.guest_order_confirm_call, name='guest_order_confirm_call'),
    path('orders/guest-abuse/', views_guest_admin.guest_abuse_report, name='guest_abuse_report'),
    path('orders/guest-abuse/block/', views_guest_admin.guest_abuse_block, name='guest_abuse_block'),
    path('orders/sale/<int:pk>/guest-block/', views_guest_admin.guest_order_block_phone, name='guest_order_block_phone'),
    path('orders/sale/<int:pk>/status/<str:status>/', views_frontend.sale_order_quick_status, name='sale_order_quick_status'),
    path('orders/sale/<int:pk>/create-challan/', views_frontend.sale_order_create_challan, name='sale_order_create_challan'),
    path('orders/sale/<int:pk>/convert-invoice/', views_frontend.sale_order_convert_invoice, name='sale_order_convert_invoice'),
]
