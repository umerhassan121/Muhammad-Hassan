"""URLs: Challans & GRN, customers, vendors.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend

urlpatterns = [
    
    # ============================================
    # CHALLANS & GRN
    # ============================================
    path('challans/', views_frontend.challan_list, name='challan_list'),
    path('grn/', views_frontend.grn_list, name='grn_list'),
    
    # ============================================
    # CUSTOMERS
    # ============================================
    path('customers/', views_frontend.customer_list, name='customer_list'),
    path('customers/create/', views_frontend.customer_create, name='customer_create'),
    path('customers/<int:pk>/update/', views_frontend.customer_update, name='customer_update'),
    path('customers/<int:pk>/ledger/', views_frontend.customer_ledger, name='customer_ledger'),
    path('customers/<int:pk>/suspend/<str:action>/', views_frontend.customer_suspend_action, name='customer_suspend_action'),
    path('people/duplicates/', views_frontend.duplicate_report, name='duplicate_report'),
    path('people/blocked/', views_frontend.blocked_list, name='blocked_list'),
    path('people/blocked/add/', views_frontend.blocked_add, name='blocked_add'),
    path('people/blocked/<int:pk>/remove/', views_frontend.blocked_remove, name='blocked_remove'),
    path('people/history/', views_frontend.account_history, name='account_history'),
    path('people/overview/', views_frontend.oversight_dashboard, name='oversight_dashboard'),
    path('people/vendor-performance/', views_frontend.vendor_performance, name='vendor_performance'),
    path('marketplace/ops/', views_frontend.marketplace_ops, name='marketplace_ops'),
    path('marketplace/ops/data/', views_frontend.marketplace_ops_data, name='marketplace_ops_data'),
    path('marketplace/dispatch/', views_frontend.dispatch_board, name='dispatch_board'),
    path('marketplace/dispatch/data/', views_frontend.dispatch_board_data, name='dispatch_board_data'),
    path('marketplace/dispatch/assign/', views_frontend.dispatch_board_assign, name='dispatch_board_assign'),
    
    # ============================================
    # VENDORS
    # ============================================
    path('vendors/', views_frontend.vendor_list, name='vendor_list'),
    path('vendors/approvals/', views_frontend.vendor_approvals, name='vendor_approvals'),
    # commission wala path generic <action> se PEHLE hona zaroori hai, warna 'commission' action ban kar 'Invalid action' aata hai
    path('vendors/approvals/account/<int:pk>/commission/', views_frontend.vendor_commission_update, name='vendor_commission_update'),
    path('vendors/approvals/account/<int:pk>/<str:action>/', views_frontend.vendor_account_action, name='vendor_account_action'),
    path('vendors/approvals/product/<int:pk>/<str:action>/', views_frontend.vendor_product_action, name='vendor_product_action'),
    path('vendors/approvals/bulk/', views_frontend.vendor_approvals_bulk, name='vendor_approvals_bulk'),
    path('vendors/<int:pk>/documents/', views_frontend.vendor_documents_review, name='vendor_documents_review'),
    path('vendors/banners/', views_frontend.shop_banner_list, name='shop_banner_list'),
    path('vendors/banners/add/', views_frontend.shop_banner_form, name='shop_banner_create'),
    path('vendors/banners/<int:pk>/edit/', views_frontend.shop_banner_form, name='shop_banner_edit'),
    path('vendors/banners/<int:pk>/toggle/', views_frontend.shop_banner_toggle, name='shop_banner_toggle'),
    path('vendors/banners/<int:pk>/delete/', views_frontend.shop_banner_delete, name='shop_banner_delete'),
    path('vendors/banners/<int:pk>/move/', views_frontend.shop_banner_move, name='shop_banner_move'),
    path('vendors/create/', views_frontend.vendor_create, name='vendor_create'),
    path('vendors/<int:pk>/update/', views_frontend.vendor_update, name='vendor_update'),
    path('vendors/<int:pk>/ledger/', views_frontend.vendor_ledger, name='vendor_ledger'),
]
