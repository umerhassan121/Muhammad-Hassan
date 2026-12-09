"""URLs: Monthly plans.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend

urlpatterns = [
    path('monthly-planner/', views_frontend.monthly_purchase_planner, name='monthly_purchase_planner'),
    path('monthly-planner/history/', views_frontend.monthly_plan_history, name='monthly_plan_history'),
    # Multi-product monthly plan (many products in one plan, one grand total)
    path('monthly-planner/multi/new/', views_frontend.monthly_plan_multi_create, name='monthly_plan_multi_create'),
    path('monthly-planner/multi/product-info/', views_frontend.monthly_plan_multi_product_info, name='monthly_plan_multi_product_info'),
    path('monthly-planner/multi/<int:pk>/', views_frontend.monthly_plan_multi_detail, name='monthly_plan_multi_detail'),
    path('monthly-planner/multi/<int:pk>/approve/', views_frontend.monthly_plan_multi_approve, name='monthly_plan_multi_approve'),
    path('monthly-planner/multi/<int:pk>/delete/', views_frontend.monthly_plan_multi_delete, name='monthly_plan_multi_delete'),
    path('monthly-planner/multi/<int:pk>/generate-po/', views_frontend.monthly_plan_multi_generate_po, name='monthly_plan_multi_generate_po'),
    path('monthly-planner/<int:pk>/', views_frontend.monthly_plan_detail, name='monthly_plan_detail'),
    path('monthly-planner/<int:pk>/approve/', views_frontend.monthly_plan_approve, name='monthly_plan_approve'),
    path('monthly-planner/<int:pk>/complete/', views_frontend.monthly_plan_complete, name='monthly_plan_complete'),
    path('monthly-planner/<int:pk>/cancel/', views_frontend.monthly_plan_cancel, name='monthly_plan_cancel'),
    path('monthly-planner/report/pdf/', views_frontend.monthly_plan_report_pdf, name='monthly_plan_report_pdf'),
    path('api/investor-requirement/', views_frontend.investor_requirement_api, name='investor_requirement_api'),
    path('monthly-planner/<int:pk>/edit/', views_frontend.monthly_plan_edit, name='monthly_plan_edit'),
    path('monthly-planner/<int:pk>/delete/', views_frontend.monthly_plan_delete, name='monthly_plan_delete'),
    path('api/check-stock-for-plan/', views_frontend.check_stock_for_plan, name='check_stock_for_plan'),
    path('monthly-planner/<int:pk>/generate-po/', views_frontend.generate_purchase_order_from_plan, name='generate_purchase_order_from_plan'),
    path('monthly-planner/<int:pk>/generate-po/quick/', views_frontend.generate_po_quick, name='generate_po_quick'),
]
