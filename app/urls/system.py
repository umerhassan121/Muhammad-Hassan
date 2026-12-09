"""URLs: General AJAX, database backup, storage.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend
from app.views_frontend.system import storage_admin

urlpatterns = [
    
    # ============================================
    # AJAX ENDPOINTS (General)
    # ============================================
    path('ajax/get-product-barcode/', views_frontend.get_product_by_barcode, name='get_product_barcode'),
    path('ajax/get-customer-balance/', views_frontend.get_customer_balance, name='get_customer_balance'),
    
    # ============================================
    # DATABASE BACKUP (Cloud Setup)
    # ============================================
    path('database-backup/', views_frontend.database_backup_view, name='database_backup'),
    # Storage (server / uploads / database ka hisaab) - superuser
    path('settings/storage/', storage_admin.storage_overview, name='storage_overview'),
    path('settings/storage/clean/', storage_admin.storage_clean, name='storage_clean'),
]
