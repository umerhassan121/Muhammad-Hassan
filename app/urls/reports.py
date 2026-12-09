"""URLs: Reports system.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend

urlpatterns = [
    
    # ============================================
    # COMPLETE REPORTS SYSTEM (34 REPORTS)
    # ============================================
    # Section 1: Dashboard & Health Reports
    path('reports/dashboard/', views_frontend.reports_dashboard, name='reports_dashboard'),
    path('reports/business-health/', views_frontend.business_health, name='business_health'),
    path('reports/profit-loss/', views_frontend.profit_loss_report, name='profit_loss_report'),
    path('reports/cash-flow/', views_frontend.cash_flow_report, name='cash_flow_report'),
    
    # Section 2: Sales Reports
    path('reports/sales-summary/', views_frontend.sales_summary_report, name='sales_summary_report'),
    path('reports/sales-forecast/', views_frontend.sales_forecast_report, name='sales_forecast_report'),
    path('reports/profit-trend/', views_frontend.profit_trend_report, name='profit_trend_report'),
    path('reports/top-products/', views_frontend.top_products_report, name='top_products_report'),
    path('reports/sales-by-hour/', views_frontend.sales_by_hour_report, name='sales_by_hour_report'),
    path('reports/sales-by-day/', views_frontend.sales_by_day_report, name='sales_by_day_report'),
    path('reports/sales-by-week/', views_frontend.sales_by_week_report, name='sales_by_week_report'),
    
    # Section 3: Customer Reports
    path('reports/customer-wise/', views_frontend.customer_wise_report, name='customer_wise_report'),
    path('reports/customer-outstanding/', views_frontend.customer_outstanding_report, name='customer_outstanding_report'),
    path('reports/accounts-receivable-aging/', views_frontend.accounts_receivable_aging, name='accounts_receivable_aging'),
    
    # Section 4: Inventory Reports
    path('reports/inventory-status/', views_frontend.inventory_status_report, name='inventory_status_report'),
    path('reports/low-stock/', views_frontend.low_stock_report, name='low_stock_report'),
    path('reports/inventory-aging/', views_frontend.inventory_aging_report, name='inventory_aging_report'),
    path('reports/stock-aging/', views_frontend.stock_aging_report, name='stock_aging_report'),
    path('reports/best-selling-categories/', views_frontend.best_selling_categories_report, name='best_selling_categories_report'),
    
    # Section 5: Comparative Reports
    path('reports/yearly-comparison/', views_frontend.yearly_comparison_report, name='yearly_comparison_report'),
    path('reports/monthly-comparison/', views_frontend.monthly_comparison_report, name='monthly_comparison_report'),
    path('reports/best-selling-brands/', views_frontend.best_selling_brands_report, name='best_selling_brands_report'),
    path('reports/monthly-closing/', views_frontend.monthly_closing_report, name='monthly_closing_report'),
    
    # Section 6: Performance Reports
    path('reports/employee-performance/', views_frontend.employee_performance_report, name='employee_performance_report'),
    path('reports/salesman-performance/', views_frontend.salesman_performance_report, name='salesman_performance_report'),
    path('reports/warehouse-performance/', views_frontend.warehouse_performance_report, name='warehouse_performance_report'),
    
    # Section 7: Tax & Return Reports
    path('reports/sales-tax-summary/', views_frontend.sales_tax_summary, name='sales_tax_summary'),
    path('reports/purchase-tax-summary/', views_frontend.purchase_tax_summary, name='purchase_tax_summary'),
    path('reports/sales-return-analysis/', views_frontend.sales_return_analysis, name='sales_return_analysis'),
    path('reports/purchase-return-analysis/', views_frontend.purchase_return_analysis, name='purchase_return_analysis'),
    path('reports/accounts-payable-aging/', views_frontend.accounts_payable_aging, name='accounts_payable_aging'),
    path('reports/vendor-wise/', views_frontend.vendor_wise_report, name='vendor_wise_report'),
    
    # Section 8: Summary Reports
    path('reports/daily-summary/', views_frontend.daily_summary_report, name='daily_summary_report'),
    path('reports/weekly-summary/', views_frontend.weekly_summary_report, name='weekly_summary_report'),
    path('reports/monthly-summary/', views_frontend.monthly_summary_report, name='monthly_summary_report'),
    path('reports/quarterly-summary/', views_frontend.quarterly_summary_report, name='quarterly_summary_report'),
    path('reports/yearly-summary/', views_frontend.yearly_summary_report, name='yearly_summary_report'),
    
    # Section 9: Export
    path('reports/export/<str:report_name>/', views_frontend.export_report_excel, name='export_report_excel'),
    
    # ============================================
    # BACKWARD COMPATIBILITY (Old Report URLs for Dashboard)
    # ============================================
    path('reports/sales/', views_frontend.sales_summary_report, name='sales_report'),
    path('reports/profit-loss/', views_frontend.profit_loss_report, name='profit_loss'),
    path('reports/monthly-closing/', views_frontend.monthly_closing_report, name='monthly_closing'),
    path('reports/range/', views_frontend.range_report_view, name='range_report'),

    # ============================================
    # INLINE ADD APIS (For Product Form)
    # ============================================
    path('api/create-category/', views_frontend.api_create_category, name='api_create_category'),
    path('api/create-brand/', views_frontend.api_create_brand, name='api_create_brand'),
    path('api/create-unit/', views_frontend.api_create_unit, name='api_create_unit'),
    path('api/create-location/', views_frontend.api_create_location, name='api_create_location'),
    path('api/create-type/', views_frontend.api_create_type, name='api_create_type'),
]
