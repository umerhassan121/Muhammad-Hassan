"""URLs: Deductions, backup, AJAX helpers, vendor pricing aur kuch admin URLs.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from django.urls import re_path
from app import views_frontend

urlpatterns = [
     path('', views_frontend.dashboard_view, name='dashboard'),
     path('sales/<int:pk>/convert-to-expense/', views_frontend.convert_sale_to_expense, name='convert_sale_to_expense'),
    path('reports/self-expense/', views_frontend.self_expense_report, name='self_expense_report'),
    path('reports/self-expense/pdf/', views_frontend.self_expense_report_pdf, name='self_expense_report_pdf'),
    path('reports/self-expense/export/', views_frontend.self_expense_export, name='self_expense_export'),
    path('sales/bulk-convert-to-expense/', views_frontend.bulk_convert_to_expense, name='bulk_convert_to_expense'),
    path('ajax/get-product-by-name/', views_frontend.get_product_by_name, name='get_product_by_name'),
    path('dividend-allocation/<int:pk>/pay/', views_frontend.mark_allocation_paid, name='mark_allocation_paid'),
    path('dividends/<int:pk>/edit/', views_frontend.dividend_edit, name='dividend_edit'),
    
    # ✅ Process deduction for a purchase
    path('purchases/<int:pk>/process-deduction/', 
         views_frontend.process_purchase_deduction, 
         name='process_purchase_deduction'),
    
    # ✅ View deduction details for a purchase
    path('purchases/<int:pk>/deduction-details/', 
         views_frontend.purchase_deduction_details, 
         name='purchase_deduction_details'),
    
    # ✅ Toggle deduction feature
    path('settings/toggle-deduction/', 
         views_frontend.toggle_shareholder_deduction, 
         name='toggle_shareholder_deduction'),
    
    # ✅ Change deduction type (equal/proportional)
    path('settings/deduction-type/', 
         views_frontend.change_deduction_type, 
         name='change_deduction_type'),
    
    # ✅ Shareholder Deduction Report
    path('reports/shareholder-deduction/', 
         views_frontend.shareholder_deduction_report, 
         name='shareholder_deduction_report'),
    
    # ✅ Shareholder Deduction Report (PDF)
    path('reports/shareholder-deduction/pdf/', 
         views_frontend.shareholder_deduction_report_pdf, 
         name='shareholder_deduction_report_pdf'),
    
    # ✅ Shareholder Deduction Report (Excel)
    path('reports/shareholder-deduction/export/', 
         views_frontend.shareholder_deduction_report_export, 
         name='shareholder_deduction_report_export'),
    
    # ✅ Bulk process deductions
    path('purchases/bulk-process-deductions/', 
         views_frontend.bulk_process_deductions, 
         name='bulk_process_deductions'),
    
    # ✅ Shareholder balance summary with deductions
    path('shareholders/balance-summary/', 
         views_frontend.shareholder_balance_summary, 
         name='shareholder_balance_summary'),
    
    # ✅ Purchase deduction history for a shareholder
    path('shareholders/<int:pk>/deduction-history/', 
         views_frontend.shareholder_deduction_history, 
         name='shareholder_deduction_history'),
         # urls.py
    path('balance-dividend/create/', views_frontend.balance_dividend_create, name='balance_dividend_create'),
    path('balance-dividend/<int:pk>/', views_frontend.balance_dividend_detail, name='balance_dividend_detail'),
    path('balance-dividend/<int:pk>/generate/', views_frontend.balance_dividend_generate, name='balance_dividend_generate'),
    path('balance-dividend/<int:pk>/distribute/', views_frontend.balance_dividend_distribute, name='balance_dividend_distribute'),
    path('balance-dividend/payment/<int:pk>/pay/', views_frontend.balance_dividend_pay, name='balance_dividend_pay'),
    path('balance-dividend/list/', views_frontend.balance_dividend_list, name='balance_dividend_list'),
    path('balance-dividend/report/', views_frontend.balance_dividend_report, name='balance_dividend_report'),
    path('balance-dividend/<int:pk>/delete/', views_frontend.balance_dividend_delete, name='balance_dividend_delete'),
    path('balance-dividend/<int:pk>/edit/', views_frontend.balance_dividend_edit, name='balance_dividend_edit'),
    
    # API Endpoints
    path('api/eligible-shareholders/', views_frontend.eligible_shareholders_api, name='eligible_shareholders_api'),
    path('api/balance-dividend-preview/', views_frontend.balance_dividend_preview_api, name='balance_dividend_preview_api'),
    path('api/dividend-profit/', views_frontend.dividend_profit_api, name='dividend_profit_api'),
    path('shareholders/<int:pk>/withdraw-from-balance/', 
         views_frontend.shareholder_withdraw_from_balance, name='shareholder_withdraw_from_balance'),
    
    path('backup/fast/', views_frontend.create_fast_backup_with_progress, name='fast_backup'),
    path('backup/background/', views_frontend.backup_in_background, name='backup_background'),
    path('backup/progress/', views_frontend.get_backup_progress, name='backup_progress'),
    path('backup/files/', views_frontend.get_backup_files_api, name='backup_files_api'),
    path('backup/stats/', views_frontend.get_backup_stats, name='backup_stats'),
    path('backup/cloud-files/', views_frontend.get_cloud_files, name='get_cloud_files'),
    re_path(r'^backup/download/(?P<filename>.+)/$', views_frontend.download_backup, name='download_backup'),
    re_path(r'^backup/delete/(?P<filename>.+)/$', views_frontend.delete_backup_file, name='delete_backup_file'),
    re_path(r'^backup/restore/(?P<filename>.+)/$', views_frontend.restore_from_cloud, name='restore_from_cloud'),
    re_path(r'^backup/restore-local/(?P<filename>.+)/$', views_frontend.restore_local_backup, name='restore_local_backup'),
    path('backup/upload/', views_frontend.upload_backup_file, name='upload_backup_file'),
    path('backup/rclone-status/', views_frontend.check_rclone_status, name='check_rclone_status'),
    path('backup/upload-all/', views_frontend.upload_all_backups, name='upload_all_backups'),
    path('vendors/<int:pk>/delete/', views_frontend.vendor_delete, name='vendor_delete'),
    
    
    path('ajax/search-products/', views_frontend.search_products_ajax, name='search_products_ajax'),
    path('ajax/ocr-match-product/', views_frontend.ocr_match_product, name='ocr_match_product'),
    path('ajax/ocr-feedback/', views_frontend.ocr_feedback, name='ocr_feedback'),
    path('ajax/ocr-catalog/', views_frontend.ocr_catalog, name='ocr_catalog'),
    path('ajax/ocr-details/', views_frontend.ocr_details, name='ocr_details'),
    path('ocr/dashboard/', views_frontend.ocr_dashboard, name='ocr_dashboard'),
    path('ajax/ocr-alias-action/', views_frontend.ocr_alias_action, name='ocr_alias_action'),
    # ✅ SAHI - Vendor Pricing Report (Matrix view)
    path('vendors/pricing-report/', views_frontend.vendor_pricing_report, name='vendor_pricing_report'),
    path('vendors/pricing-report/export/', views_frontend.vendor_pricing_report_export, name='vendor_pricing_report_export'),
    path('products/import-export/', views_frontend.product_import_export, name='product_import_export'),
    path('products/import/', views_frontend.product_import, name='product_import'),
    path('products/export/csv/', views_frontend.product_export_csv, name='product_export_csv'),
    path('products/export/excel/', views_frontend.product_export_excel, name='product_export_excel'),
    path('products/export/all/', views_frontend.product_export_all, name='product_export_all'),
    path('products/export/template/', views_frontend.product_export_template, name='product_export_template'),
    path('api/product/create/', views_frontend.api_create_product, name='api_create_product'),
]
