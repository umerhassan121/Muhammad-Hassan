"""URLs: Accounting aur loans.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend

urlpatterns = [
    
    # Dashboard
    path('accounts/', views_frontend.accounts_dashboard, name='accounts_dashboard'),
    
    # Chart of Accounts
    path('accounts/chart/', views_frontend.chart_of_accounts, name='chart_of_accounts'),
    path('accounts/chart/create/', views_frontend.account_create, name='account_create'),
    path('accounts/chart/<int:pk>/edit/', views_frontend.account_edit, name='account_edit'),
    path('accounts/chart/<int:pk>/delete/', views_frontend.account_delete, name='account_delete'),
    
    # Journal Entries
    path('accounts/journal/', views_frontend.journal_entry_list, name='journal_entry_list'),
    path('accounts/journal/create/', views_frontend.journal_entry_create, name='journal_entry_create'),
    path('accounts/journal/<int:pk>/', views_frontend.journal_entry_detail, name='journal_entry_detail'),
    path('accounts/journal/<int:pk>/post/', views_frontend.journal_entry_post, name='journal_entry_post'),
    path('accounts/journal/<int:pk>/reverse/', views_frontend.journal_entry_reverse, name='journal_entry_reverse'),
    path('accounts/journal/<int:pk>/delete/', views_frontend.journal_entry_delete, name='journal_entry_delete'),
    
    # General Ledger
    path('accounts/ledger/', views_frontend.general_ledger, name='general_ledger'),
    path('accounts/ledger/<int:account_id>/', views_frontend.account_ledger, name='account_ledger'),
    
    # Trial Balance
    path('accounts/trial-balance/', views_frontend.trial_balance, name='trial_balance'),
    path('accounts/trial-balance/generate/', views_frontend.generate_trial_balance, name='generate_trial_balance'),
    
    # Financial Statements
    path('accounts/balance-sheet/', views_frontend.balance_sheet, name='balance_sheet'),
    path('accounts/profit-loss/', views_frontend.profit_loss_statement, name='profit_loss_statement'),
    path('accounts/cash-flow/', views_frontend.cash_flow_statement, name='cash_flow_statement'),
    
    # Periods
    path('accounts/periods/', views_frontend.financial_periods, name='financial_periods'),
    path('accounts/periods/create/', views_frontend.financial_period_create, name='financial_period_create'),
    path('accounts/periods/<int:pk>/close/', views_frontend.financial_period_close, name='financial_period_close'),
    
    # Reports
    path('accounts/reports/', views_frontend.accounts_reports, name='accounts_reports'),
    path('accounts/reports/export/', views_frontend.export_accounts_report, name='export_accounts_report'),
    path('api/users/bulk-action/', views_frontend.bulk_user_action, name='bulk_user_action'),
    path('api/users/<int:user_id>/quick-view/', views_frontend.quick_view_user, name='quick_view_user'),
    path('api/users/activity-stats/', views_frontend.user_activity_stats, name='user_activity_stats'),
    path('users/export/', views_frontend.export_users, name='export_users'),
    path('permission-matrix/', views_frontend.permission_matrix, name='permission_matrix'),
    path('api/permission-matrix/', views_frontend.permission_matrix_api, name='permission_matrix_api'),
    path('api/permission-matrix/save/', views_frontend.permission_matrix_save, name='permission_matrix_save'),
    path('vendors/<int:pk>/ledger-report/', views_frontend.vendor_ledger_report, name='vendor_ledger_report'),
    path('vendors/<int:pk>/ledger-export/', views_frontend.vendor_ledger_export, name='vendor_ledger_export'),
    path('vendors/<int:pk>/ledger-pdf/', views_frontend.vendor_ledger_pdf, name='vendor_ledger_pdf'),
    path('vendors/purchase-product-report/', views_frontend.vendor_purchase_product_report, name='vendor_purchase_product_report'),
    path('vendors/purchase-product-export/', views_frontend.vendor_purchase_product_export, name='vendor_purchase_product_export'),
    path('vendors/purchase-product-pdf/', views_frontend.vendor_purchase_product_pdf, name='vendor_purchase_product_pdf'),
    path('ajax/search-products-purchase/', views_frontend.search_products_purchase, name='search_products_purchase'),
    path('ajax/purchase-source-cash/', views_frontend.purchase_source_cash, name='purchase_source_cash'),
    path('loan-returns/', views_frontend.loan_return_list, name='loan_return_list'),
    path('loan-returns/create/', views_frontend.loan_return_create, name='loan_return_create'),
    path('loan-returns/<int:pk>/', views_frontend.loan_return_detail, name='loan_return_detail'),
    path('loan-returns/<int:pk>/pay/', views_frontend.loan_return_pay, name='loan_return_pay'),
    path('loan-returns/<int:pk>/delete/', views_frontend.loan_return_delete, name='loan_return_delete'),
    path('loans/<int:pk>/delete/', views_frontend.loan_delete, name='loan_delete'),
    path('loans/dashboard/', views_frontend.loan_dashboard, name='loan_dashboard'),
    path('loans/export/excel/', views_frontend.loan_export_report, name='loan_export_report'),
    path('loans/export/pdf/', views_frontend.loan_export_pdf, name='loan_export_pdf'),
    path('loans-given/dashboard/', views_frontend.loan_given_dashboard, name='loan_given_dashboard'),
    path('loans-given/', views_frontend.loan_given_list, name='loan_given_list'),
    path('loans-given/create/', views_frontend.loan_given_create, name='loan_given_create'),
    path('loans-given/<int:pk>/', views_frontend.loan_given_detail, name='loan_given_detail'),
    path('loans-given/<int:pk>/pay/', views_frontend.loan_given_pay, name='loan_given_pay'),
    path('loans-given/<int:pk>/delete/', views_frontend.loan_given_delete, name='loan_given_delete'),
    path('returns/purchase/<int:pk>/delete/', views_frontend.purchase_return_delete, name='purchase_return_delete'),
    path('ajax/get-purchase-return-history/', views_frontend.get_purchase_return_history, name='get_purchase_return_history'),
    path('vendors/<int:pk>/ledger/pay/', views_frontend.vendor_ledger_pay, name='vendor_ledger_pay'),
    path('customers/<int:pk>/ledger/pay/', views_frontend.customer_ledger_pay, name='customer_ledger_pay'),
]
