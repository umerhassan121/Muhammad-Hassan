"""URLs: Reviews, disputes, vendor payouts, staff, branches.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app.customer import views_dispute_responses
from app.customer import views_disputes
from app.customer import views_vendor_branches
from app.customer import views_vendor_documents
from app.customer import views_vendor_payouts
from app.customer import views_vendor_schedule
from app.customer import views_vendor_staff
from app.customer import views_vendor_statements
from app.customer import views_vendor_books
from app.customer import views_vendor_support
from app.views_frontend.purchase import disputes as views_admin_disputes

urlpatterns = [
     path('shop/order/<int:order_id>/dispute/', views_disputes.dispute_create, name='dispute_create'),
     path('shop/vendor/payouts/', views_vendor_payouts.vendor_payouts, name='vendor_payouts'),
     path('shop/vendor/schedule/', views_vendor_schedule.vendor_item_schedule, name='vendor_item_schedule'),
     path('shop/vendor/help/', views_vendor_support.vendor_help, name='vendor_help'),
     path('shop/vendor/support/', views_vendor_support.vendor_support, name='vendor_support'),
     path('shop/vendor/support/<int:pk>/', views_vendor_support.vendor_support_detail, name='vendor_support_detail'),
     path('shop/vendor/statements/', views_vendor_statements.vendor_statements, name='vendor_statements'),
     path('shop/vendor/statements/pdf/', views_vendor_statements.vendor_statement_pdf, name='vendor_statement_pdf'),
     path('shop/vendor/purchases/', views_vendor_books.vendor_purchases, name='vendor_purchases'),
     path('shop/vendor/purchases/<int:pk>/cancel/', views_vendor_books.vendor_purchase_cancel, name='vendor_purchase_cancel'),
     path('shop/vendor/expenses/', views_vendor_books.vendor_expenses, name='vendor_expenses'),
     path('shop/vendor/expenses/<int:pk>/cancel/', views_vendor_books.vendor_expense_cancel, name='vendor_expense_cancel'),
     path('shop/vendor/profit/', views_vendor_books.vendor_profit, name='vendor_profit'),
     path('shop/vendor/profit/csv/', views_vendor_books.vendor_profit_export, name='vendor_profit_export'),
     path('shop/vendor/staff/', views_vendor_staff.vendor_staff, name='vendor_staff'),
     path('shop/vendor/documents/', views_vendor_documents.vendor_documents, name='vendor_documents'),
     path('shop/vendor/documents/<int:pk>/file/', views_vendor_documents.vendor_document_file, name='vendor_document_file'),
     path('shop/vendor/switch-store/', views_vendor_staff.vendor_switch_store, name='vendor_switch_store'),
     path('shop/vendor/branches/', views_vendor_branches.vendor_branches, name='vendor_branches'),
     path('shop/vendor/branches/copy/', views_vendor_branches.vendor_branch_copy, name='vendor_branch_copy'),
     path('shop/vendor/branches/<int:pk>/<str:action>/', views_vendor_branches.vendor_branch_action, name='vendor_branch_action'),
     path('shop/vendor/staff/<int:pk>/<str:action>/', views_vendor_staff.vendor_staff_action, name='vendor_staff_action'),
     path('shop/vendor/payouts/<int:pk>/cancel/', views_vendor_payouts.vendor_payout_cancel, name='vendor_payout_cancel'),
     path('shop/vendor/disputes/', views_dispute_responses.vendor_disputes, name='vendor_disputes'),
     path('shop/vendor/disputes/<int:pk>/', views_dispute_responses.vendor_dispute_detail, name='vendor_dispute_detail'),
     path('shop/rider/disputes/', views_dispute_responses.rider_disputes, name='rider_disputes'),
     path('shop/rider/disputes/<int:pk>/', views_dispute_responses.rider_dispute_detail, name='rider_dispute_detail'),
     path('disputes/', views_admin_disputes.dispute_list, name='dispute_list'),
     path('disputes/<int:pk>/', views_admin_disputes.dispute_detail, name='dispute_detail'),
]
