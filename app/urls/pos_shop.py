"""URLs: POS, shift, shop tools, routes.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend
from app.backoffice import views_testing
from app.licensing import views as license_views
from app.views_frontend.pos_sales import pos as pos_views
from app.views_frontend.pos_sales import routes as route_views
from app.views_frontend.pos_sales import shift as shift_views
from app.views_frontend.pos_sales import shop_tools
from app.views_frontend.system.settings_center import settings_center

urlpatterns = [
     path('testing/run-auto/', views_testing.test_run_auto, name='test_run_auto'),
     path('testing/run-auto/status/', views_testing.test_auto_status, name='test_auto_status'),   
     path('testing/suites/<int:pk>/', views_testing.test_suite_detail, name='test_suite_detail'),
     path('testing/run-auto/stop/', views_testing.test_auto_stop, name='test_auto_stop'),
     path('settings/center/', settings_center, name='settings_center'),
     path('settings/<str:tab>/', settings_center, name='settings_center_tab'),
     path('sales/pos/', pos_views.pos_screen, name='pos_screen'),
     path('sales/pos/products/', pos_views.pos_products, name='pos_products'),
     path('sales/pos/customers/', pos_views.pos_customers, name='pos_customers'),
     path('sales/pos/checkout/', pos_views.pos_checkout, name='pos_checkout'),
     path('sales/pos/catalog/', pos_views.pos_catalog, name='pos_catalog'),
     path('sales/shift/status/', shift_views.shift_status, name='shift_status'),
     path('sales/shift/open/', shift_views.shift_open, name='shift_open'),
     path('sales/shift/movement/', shift_views.shift_movement, name='shift_movement'),
     path('sales/shift/close/', shift_views.shift_close, name='shift_close'),
     path('sales/shift/<int:pk>/close/', shift_views.shift_close, name='shift_close_pk'),
     path('license/', license_views.license_page, name='license_page'),
     path('sales/shift/<int:pk>/report/', shift_views.shift_report, name='shift_report'),
     path('sales/shifts/', shift_views.shift_list, name='shift_list'),
     path('reports/profit-analysis/', views_frontend.profit_analysis, name='profit_analysis'),
     path('sales/pos/recent/', shop_tools.recent_bills, name='pos_recent'),
     path('sales/pos/bill/<int:pk>/', shop_tools.bill_detail, name='pos_bill'),
     path('sales/pos/void/', shop_tools.pos_void, name='pos_void'),
     path('inventory/stock-register/', shop_tools.stock_register, name='stock_register'),

     # Salesman Route Step 1 - admin route pages
     path('routes/', route_views.route_list, name='route_list'),
     path('routes/new/', route_views.route_create, name='route_create'),
     path('routes/<int:pk>/', route_views.route_edit, name='route_edit'),

     # Step 4 - customer / vendor statements and ageing from the general ledger
     path('customers/<int:pk>/statement/', views_frontend.customer_statement, name='customer_statement'),
     path('vendors/<int:pk>/statement/', views_frontend.vendor_statement, name='vendor_statement'),
     path('reports/ledger/receivable-aging/', views_frontend.gl_receivable_aging, name='gl_receivable_aging'),
     path('reports/ledger/payable-aging/', views_frontend.gl_payable_aging, name='gl_payable_aging'),

     # Income Sources - parent / child sources with daily income, expense and profit
     path('income-sources/', views_frontend.income_dashboard, name='income_dashboard'),
     path('income-sources/daily/', views_frontend.income_daily_entry, name='income_daily_entry'),
     path('income-sources/reconcile/', views_frontend.income_reconcile, name='income_reconcile'),
     path('income-sources/assistant/ask/', views_frontend.income_assistant_ask, name='income_assistant_ask'),
     path('income-sources/reports/', views_frontend.income_reports, name='income_reports'),
     path('income-sources/common-cash/', views_frontend.income_common_cash, name='income_common_cash'),
     path('income-sources/forecast/', views_frontend.income_forecast, name='income_forecast'),
     path('income-sources/forecast/target/', views_frontend.income_forecast_target, name='income_forecast_target'),
     path('income-sources/add/', views_frontend.income_source_create, name='income_source_create'),
     path('income-sources/<int:pk>/', views_frontend.income_source_detail, name='income_source_detail'),
     path('income-sources/<int:pk>/edit/', views_frontend.income_source_edit, name='income_source_edit'),
     path('income-sources/<int:pk>/toggle/', views_frontend.income_source_toggle, name='income_source_toggle'),
     path('income-sources/<int:pk>/delete/', views_frontend.income_source_delete, name='income_source_delete'),
     path('income-sources/entry/<int:pk>/delete/', views_frontend.income_entry_delete, name='income_entry_delete'),
     path('income-sources/<int:pk>/saving/add/', views_frontend.income_saving_add, name='income_saving_add'),
     path('income-sources/saving/<int:pk>/delete/', views_frontend.income_saving_delete, name='income_saving_delete'),
     path('income-sources/<int:pk>/parent-due/add/', views_frontend.income_due_add, name='income_due_add'),
     path('income-sources/parent-due/<int:pk>/delete/', views_frontend.income_due_delete, name='income_due_delete'),
     path('income-sources/<int:pk>/udhaar/add/', views_frontend.income_loan_add, name='income_loan_add'),
     path('income-sources/udhaar/<int:pk>/delete/', views_frontend.income_loan_delete, name='income_loan_delete'),
     path('income-sources/<int:pk>/saving/target/', views_frontend.income_saving_target, name='income_saving_target'),
     path('income-sources/<int:pk>/service/add/', views_frontend.income_service_add, name='income_service_add'),
     path('income-sources/service/<int:pk>/payment/', views_frontend.income_service_payment, name='income_service_payment'),
     path('income-sources/service/<int:pk>/delete/', views_frontend.income_service_delete, name='income_service_delete'),
     path('income-sources/service-payment/<int:pk>/delete/', views_frontend.income_service_payment_delete, name='income_service_payment_delete'),

     # ============================================
     # STEP 6: routes merged from Prfinal (B). A routes above are untouched.
     # Skipped on purpose (A already has an equivalent): wishlist (A=favourites), forgot/reset password,
     # remove_from_cart(int), product_delete. Held for the Coupon decision: vendor_coupons x3, my_coupons.
     # ============================================
     # --- Shop traffic analytics (admin) + banner click tracking
     path('traffic-analytics/', views_frontend.traffic_analytics, name='traffic_analytics'),
     path('traffic-analytics/export/', views_frontend.traffic_export, name='traffic_export'),
     path('traffic-analytics/product-search/', views_frontend.traffic_product_search, name='traffic_product_search'),
     path('traffic-analytics/keyword-action/', views_frontend.traffic_keyword_action, name='traffic_keyword_action'),
     path('traffic-analytics/send-summary/', views_frontend.traffic_send_summary, name='traffic_send_summary'),
     path('traffic-analytics/cart-followup/', views_frontend.traffic_cart_followup, name='traffic_cart_followup'),
     path('traffic-analytics/hide-item/', views_frontend.traffic_hide_item, name='traffic_hide_item'),
]
