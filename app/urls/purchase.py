"""URLs: Purchase orders aur purchases.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend

urlpatterns = [
    
    # ============================================
    # PURCHASE ORDERS
    # ============================================
    path('orders/purchase/', views_frontend.purchase_order_list, name='purchase_order_list'),
    path('orders/purchase/products/', views_frontend.purchase_order_products, name='purchase_order_products'),
    path('orders/purchase/<int:pk>/edit/', views_frontend.purchase_order_edit, name='purchase_order_edit'),
    path('orders/purchase/<int:pk>/print/', views_frontend.purchase_order_print, name='purchase_order_print'),
    path('orders/purchase/<int:pk>/duplicate/', views_frontend.purchase_order_duplicate, name='purchase_order_duplicate'),
    path('orders/purchase/create/', views_frontend.purchase_order_create, name='purchase_order_create'),
    path('orders/purchase/<int:pk>/', views_frontend.purchase_order_detail, name='purchase_order_detail'),
    path('orders/purchase/<int:pk>/status/<str:status>/', views_frontend.purchase_order_quick_status, name='purchase_order_quick_status'),
    path('orders/purchase/<int:pk>/create-grn/', views_frontend.purchase_order_create_grn, name='purchase_order_create_grn'),
    
    # ============================================
    # PURCHASES
    # ============================================
    path('purchases/', views_frontend.purchase_list, name='purchase_list'),
    path('purchases/create/', views_frontend.purchase_create, name='purchase_create'),
    path('purchases/<int:pk>/pdf/', views_frontend.purchase_pdf, name='purchase_pdf'),
]
