"""URLs: Warehouses, products, inventory, returns.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend
from app.views_frontend.inventory.price_check import price_check
from app.views_frontend.inventory.order_list_simple import what_to_order

urlpatterns = [
    
    # ============================================
    # WAREHOUSES
    # ============================================
    path('warehouses/', views_frontend.warehouse_list, name='warehouse_list'),
    path('warehouses/create/', views_frontend.warehouse_create, name='warehouse_create'),
    path('warehouses/<int:pk>/update/', views_frontend.warehouse_update, name='warehouse_update'),
    path('warehouses/<int:pk>/inventory/', views_frontend.warehouse_inventory, name='warehouse_inventory'),
    path('warehouses/<int:pk>/delete/', views_frontend.warehouse_delete, name='warehouse_delete'),

    # ============================================
    # PRODUCTS
    # ============================================
    path('what-to-order/', what_to_order, name='what_to_order'),
    path('price-check/', price_check, name='price_check'),
    path('products/', views_frontend.product_list, name='product_list'),
    path('products/create/', views_frontend.product_create, name='product_create'),
    path('products/<int:pk>/update/', views_frontend.product_update, name='product_update'),
    path('products/<int:pk>/delete/', views_frontend.product_delete, name='product_delete'),
    
    # ============================================
    # INVENTORY
    # ============================================
    path('inventory/', views_frontend.inventory_list, name='inventory_list'),
    path('batches/', views_frontend.batch_list, name='batch_list'),
    path('batches/export/', views_frontend.batch_export, name='batch_export'),
    path('ajax/update-batch-selling-price/', views_frontend.update_batch_selling_price, name='update_batch_sp'),
    path('ajax/bulk-update-batch-selling-price/', views_frontend.bulk_update_batch_selling_price, name='bulk_update_batch_sp'),
    path('price-history/', views_frontend.price_history_list, name='price_history'),
    path('price-history/undo/run/<uuid:run_id>/', views_frontend.price_undo, name='price_undo_run'),
    path('price-history/undo/change/<int:log_id>/', views_frontend.price_undo, name='price_undo_change'),
    
    # ============================================
    # RETURNS (Purchase & Sale)
    # ============================================
    path('returns/purchase/', views_frontend.purchase_return_list, name='purchase_return_list'),
    path('returns/purchase/create/', views_frontend.purchase_return_create, name='purchase_return_create'),
    path('returns/purchase/<int:pk>/', views_frontend.purchase_return_detail, name='purchase_return_detail'),
    
    path('returns/sale/', views_frontend.sale_return_list, name='sale_return_list'),
    path('returns/sale/create/', views_frontend.sale_return_create, name='sale_return_create'),
    path('returns/sale/<int:pk>/', views_frontend.sale_return_detail, name='sale_return_detail'),
    path('returns/sale/<int:pk>/delete/', views_frontend.sale_return_delete, name='sale_return_delete'),
    path('ajax/get-sale-return-history/', views_frontend.get_sale_return_history, name='get_sale_return_history'),
        
    path('ajax/get-purchase-products/', views_frontend.get_purchase_products, name='get_purchase_products'),
    path('ajax/get-sale-products/', views_frontend.get_sale_products, name='get_sale_products'),
]
