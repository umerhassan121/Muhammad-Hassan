"""URLs: Production module.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend

urlpatterns = [
    
    # ============================================
    # PRODUCTION MODULE
    # ============================================
    path('production/orders/', views_frontend.production_order_list, name='production_order_list'),
    path('production/orders/create/', views_frontend.production_order_create, name='production_order_create'),
    path('production/orders/<int:pk>/', views_frontend.production_order_detail, name='production_order_detail'),
    path('production/orders/<int:pk>/edit/', views_frontend.production_order_edit, name='production_order_edit'),
    path('production/orders/<int:pk>/delete/', views_frontend.production_order_delete, name='production_order_delete'),
    path('production/orders/<int:pk>/start/', views_frontend.production_order_start, name='production_order_start'),
    path('production/orders/<int:pk>/complete/', views_frontend.production_order_complete, name='production_order_complete'),
    
    path('production/bom/<int:pk>/add/', views_frontend.production_bom_add, name='production_bom_add'),
    path('production/bom/<int:pk>/edit/', views_frontend.production_bom_edit, name='production_bom_edit'),
    path('production/bom/<int:pk>/delete/', views_frontend.production_bom_delete, name='production_bom_delete'),
    
    path('production/operations/<int:pk>/add/', views_frontend.production_operation_add, name='production_operation_add'),
    path('production/operations/<int:pk>/start/', views_frontend.production_operation_start, name='production_operation_start'),
    path('production/operations/<int:pk>/complete/', views_frontend.production_operation_complete, name='production_operation_complete'),
    
    path('production/stock/produce/<int:pk>/', views_frontend.production_produce_stock, name='production_produce_stock'),
    
    path('production/transfers/', views_frontend.transfer_order_list, name='transfer_order_list'),
    path('production/transfers/create/', views_frontend.transfer_order_create, name='transfer_order_create'),
    path('production/transfers/<int:pk>/', views_frontend.transfer_order_detail, name='transfer_order_detail'),
    path('production/transfers/<int:pk>/approve/', views_frontend.transfer_order_approve, name='transfer_order_approve'),
    path('production/transfers/<int:pk>/deliver/', views_frontend.transfer_order_deliver, name='transfer_order_deliver'),
    
    path('production/reports/', views_frontend.production_report, name='production_report'),
    path('production/reports/<int:pk>/pdf/', views_frontend.production_report_pdf, name='production_report_pdf'),
    
    path('ajax/get-product-stock/', views_frontend.get_product_stock, name='get_product_stock'),
    path('ajax/get-product-bom/', views_frontend.get_product_bom_template, name='get_product_bom_template'),
]
