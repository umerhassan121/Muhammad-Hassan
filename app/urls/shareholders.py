"""URLs: Shareholders, dividends, DRIP, buyback, discount aur loan.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend

urlpatterns = [
    
    # ============================================
    # SHAREHOLDER URLS
    # ============================================
    path('shareholders/', views_frontend.shareholder_dashboard, name='shareholder_dashboard'),
    path('shareholders/list/', views_frontend.shareholder_list, name='shareholder_list'),
    path('shareholders/create/', views_frontend.shareholder_create, name='shareholder_create'),
    path('shareholders/<int:pk>/', views_frontend.shareholder_detail, name='shareholder_detail'),
    path('shareholders/<int:pk>/edit/', views_frontend.shareholder_edit, name='shareholder_edit'),
    path('shareholders/<int:pk>/delete/', views_frontend.shareholder_delete, name='shareholder_delete'),

    path('shares/', views_frontend.share_list, name='share_list'),

    path('transfers/', views_frontend.share_transfer_list, name='share_transfer_list'),
    path('transfers/create/', views_frontend.share_transfer_create, name='share_transfer_create'),
    path('transfers/<int:pk>/', views_frontend.share_transfer_detail, name='share_transfer_detail'),
    path('transfers/<int:pk>/approve/', views_frontend.share_transfer_approve, name='share_transfer_approve'),
    path('transfers/<int:pk>/complete/', views_frontend.share_transfer_complete, name='share_transfer_complete'),
    path('transfers/<int:pk>/reject/', views_frontend.share_transfer_reject, name='share_transfer_reject'),

    # ============================================
    # DIVIDEND URLS (Complete)
    # ============================================
    path('dividends/', views_frontend.dividend_list, name='dividend_list'),
    path('dividends/create/', views_frontend.dividend_create, name='dividend_create'),
    path('dividends/<int:pk>/', views_frontend.dividend_detail, name='dividend_detail'),
    path('dividends/<int:pk>/generate-payments/', views_frontend.generate_dividend_payments, name='generate_dividend_payments'),
    path('dividend-payment/<int:pk>/mark-paid/', views_frontend.mark_dividend_paid, name='mark_dividend_paid'),

    # ============================================
    # DIVIDEND PREVIEW API (NEW)
    # ============================================
    path('api/dividend-preview/', views_frontend.dividend_preview_api, name='dividend_preview_api'),

    # ============================================
    # SHARE PRICE & MEETINGS
    # ============================================
    path('prices/', views_frontend.share_price_list, name='share_price_list'),
    
    # Shareholder Meetings (Existing)
    path('meetings/', views_frontend.meeting_list, name='meeting_list'),
    path('meetings/create/', views_frontend.meeting_create, name='meeting_create'),
    path('meetings/<int:pk>/', views_frontend.meeting_detail, name='meeting_detail'),
    path('meetings/<int:pk>/attendance/', views_frontend.meeting_mark_attendance, name='meeting_mark_attendance'),

    # ============================================
    # SHAREHOLDER REPORTS
    # ============================================
    path('reports/shareholder/', views_frontend.shareholder_report, name='shareholder_report'),
    path('reports/shareholder/pdf/', views_frontend.shareholder_report_pdf, name='shareholder_report_pdf'),
    path('api/shareholder/dashboard/', views_frontend.shareholder_dashboard_api, name='shareholder_dashboard_api'),

    # ============================================
    # DRIP & BUYBACK URLS
    # ============================================
    path('drip/dashboard/', views_frontend.drip_dashboard, name='drip_dashboard'),
    path('drip/enroll/<int:drip_id>/', views_frontend.drip_enroll, name='drip_enroll'),
    path('drip/unenroll/<int:enrollment_id>/', views_frontend.drip_unenroll, name='drip_unenroll'),
    path('drip/process/<int:dividend_payment_id>/', views_frontend.drip_process, name='drip_process'),
    path('drip/bulk-process/', views_frontend.drip_bulk_process, name='drip_bulk_process'),
    
    path('buyback/', views_frontend.buyback_list, name='buyback_list'),
    path('buyback/create/', views_frontend.buyback_create, name='buyback_create'),
    path('buyback/<int:pk>/', views_frontend.buyback_detail, name='buyback_detail'),
    path('buyback/<int:pk>/offer/', views_frontend.buyback_offer, name='buyback_offer'),
    
    # ============================================
    # SHAREHOLDER DISCOUNT & LOAN URLS
    # ============================================
    path('discounts/', views_frontend.discount_list, name='discount_list'),
    path('discounts/apply/', views_frontend.apply_discount, name='apply_discount'),
    path('discounts/my-discounts/', views_frontend.my_discounts, name='my_discounts'),
    
    path('loans/', views_frontend.loan_list, name='loan_list'),
    path('loans/create/', views_frontend.loan_create, name='loan_create'),
    path('loans/<int:pk>/', views_frontend.loan_detail, name='loan_detail'),
    path('loans/<int:pk>/pay/', views_frontend.loan_pay, name='loan_pay'),
    path('loans/<int:pk>/statement/', views_frontend.loan_statement, name='loan_statement'),
]
