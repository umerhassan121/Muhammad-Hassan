"""URLs: Login, logout, salary slip, shareholder cash balance aur shareholder portal.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.contrib.auth import views as auth_views
from django.urls import path
from .. import views
from app import views_frontend
from app.security import views_admin_reset

urlpatterns = [
    # AUTHENTICATION
    # ============================================
    path('set-language/<str:code>/', views_frontend.set_language, name='set_language'),
    path('settings/translations/', views_frontend.translation_manager, name='translation_manager'),
    path('settings/translations/save/', views_frontend.translation_save, name='translation_save'),
    path('settings/translations/add/', views_frontend.translation_add, name='translation_add'),
    path('settings/translations/delete/', views_frontend.translation_delete, name='translation_delete'),
    path('settings/translations/review/', views_frontend.translation_review, name='translation_review'),
    path('settings/translations/auto-run/', views_frontend.translation_auto_run, name='translation_auto_run'),
    path('settings/translations/toggle-auto/', views_frontend.translation_toggle_auto, name='translation_toggle_auto'),
    path('settings/translations/seed/', views_frontend.translation_seed, name='translation_seed'),
    path('settings/translations/export/', views_frontend.translation_export, name='translation_export'),
    path('settings/translations/import/', views_frontend.translation_import, name='translation_import'),
    path('i18n/dictionary/<str:code>.js', views_frontend.i18n_dictionary, name='i18n_dictionary'),
    path('i18n/collect/', views_frontend.i18n_collect, name='i18n_collect'),
    path('login/', auth_views.LoginView.as_view(
        template_name='auth/login.html',
        redirect_authenticated_user=True
    ), name='login'),
    path('login/forgot/', views_admin_reset.admin_forgot_password, name='admin_forgot_password'),
    path('login/reset/', views_admin_reset.admin_reset_password, name='admin_reset_password'),
    path('settings/toggle/<str:setting_key>/', views_frontend.toggle_setting, name='toggle_setting'),
    path('production/stock/consume/<int:pk>/', views_frontend.production_consume_stock, name='production_consume_stock'),
    path('cash/', views_frontend.cash_dashboard, name='cash_dashboard'),
    path('cash/add/', views_frontend.cash_add, name='cash_add'),
    path('cash/withdraw/', views_frontend.cash_withdraw, name='cash_withdraw'),
    path('cash/transactions/', views_frontend.cash_transactions, name='cash_transactions'),
    path('cash/set-opening/', views_frontend.cash_set_opening, name='cash_set_opening'),
    path('cash/report/', views_frontend.cash_report, name='cash_report'),
    path('ajax/cash-balance/', views_frontend.get_cash_balance, name='get_cash_balance'),
    path('shop/verify-order-token/<str:token>/', views.verify_order_token, name='verify_order_token'),
 
    # Salary Slip Print (HTML Version)
    path('hr/salary-slip/<int:pk>/', views_frontend.print_salary_slip_html, name='print_salary_slip'),
    
    path('prices/create/', views_frontend.share_price_create, name='share_price_create'),
    #path('verify-order-token/<str:token>/', views.verify_order_token, name='verify_order_token'),
    # Custom logout view
    path('logout/', views_frontend.custom_logout, name='logout'),
    path('shareholder/deposit/', views_frontend.shareholder_portal_deposit, name='shareholder_portal_deposit'),
    path('shareholder/withdraw/', views_frontend.shareholder_portal_withdraw, name='shareholder_portal_withdraw'),
    path('shareholder/buy-shares/', views_frontend.shareholder_portal_buy_shares, name='shareholder_portal_buy_shares'),
    path('shareholder/sell-shares/', views_frontend.shareholder_portal_sell_shares, name='shareholder_portal_sell_shares'),
    path('shareholder/get-share-price/', views_frontend.shareholder_get_share_price, name='shareholder_get_share_price'),
    path('shareholder/get-balance/', views_frontend.shareholder_get_balance, name='shareholder_get_balance'),
    
    
    # ============================================
    # SHAREHOLDER CASH BALANCE URLS
    # ============================================
    path('shareholders/balance/dashboard/', views_frontend.shareholder_balance_dashboard, name='shareholder_balance_dashboard'),
    path('shareholders/balance/<int:pk>/', views_frontend.shareholder_balance_detail, name='shareholder_balance_detail'),
    path('shareholders/balance/<int:pk>/deposit/', views_frontend.shareholder_deposit, name='shareholder_deposit'),
    path('shareholders/balance/<int:pk>/withdraw/', views_frontend.shareholder_withdraw, name='shareholder_withdraw'),
    path('shareholders/balance/<int:pk>/transfer/', views_frontend.shareholder_transfer_balance, name='shareholder_transfer_balance'),
    path('shareholders/balance/<int:pk>/adjust/', views_frontend.shareholder_adjust_balance, name='shareholder_adjust_balance'),
    path('shareholders/balance/<int:pk>/export/', views_frontend.shareholder_transactions_export, name='shareholder_transactions_export'),
    path('shareholders/balance/<int:pk>/pdf/', views_frontend.shareholder_balance_report_pdf, name='shareholder_balance_report_pdf'),
    path('api/shareholder-balance/', views_frontend.shareholder_balance_api, name='shareholder_balance_api'),
    
    # ============================================
    # SHAREHOLDER PORTAL URLS (NEW)
    # ============================================
    path('investor/login/', views_frontend.shareholder_login, name='shareholder_login'),
    path('shareholder/logout/', views_frontend.shareholder_logout, name='shareholder_logout'),
    path('shareholder/dashboard/', views_frontend.shareholder_portal_dashboard, name='shareholder_portal_dashboard'),
    path('shareholder/profile/', views_frontend.shareholder_portal_profile, name='shareholder_portal_profile'),
    path('shareholder/certificates/', views_frontend.shareholder_portal_certificates, name='shareholder_portal_certificates'),
    path('shareholder/transactions/', views_frontend.shareholder_portal_transactions, name='shareholder_portal_transactions'),
    path('shareholder/certificate/<int:pk>/download/', views_frontend.shareholder_portal_download_certificate, name='shareholder_portal_download_certificate'),
]
