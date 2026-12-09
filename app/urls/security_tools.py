"""URLs: Security, BI, testing, documents, profile, password change.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.contrib.auth import views as auth_views
from django.urls import path
from app import views_frontend
from app.backoffice import views_bi
from app.backoffice import views_document
from app.backoffice import views_testing
from app.security import views_security
from app.security import views_totp

urlpatterns = [
    path('security/', views_security.security_dashboard, name='security_dashboard'),
    path('security/settings/', views_security.security_settings_view, name='security_settings'),
    path('security/two-factor/', views_security.two_factor_setup, name='two_factor_setup'),
    path('security/authenticator/', views_totp.totp_setup, name='totp_setup'),
    path('security/two-factor/verify/', views_security.two_factor_verify, name='two_factor_verify'),
    path('security/ip-whitelist/', views_security.ip_whitelist_view, name='ip_whitelist'),
    path('security/ip-blacklist/', views_security.ip_blacklist_view, name='ip_blacklist'),
    path('security/locked-accounts/', views_security.locked_accounts_view, name='locked_accounts'),
    path('security/logs/', views_security.security_logs, name='security_logs'),
    path('security/alerts/', views_security.security_alerts_view, name='security_alerts'),
    path('security/api-keys/', views_security.api_key_management, name='api_key_management'),
    path('security/change-password/', views_security.change_password_security, name='change_password_security'),
    path('bi/', views_bi.bi_dashboard, name='bi_dashboard'),
    path('bi/dashboards/', views_bi.bi_dashboards_list, name='bi_dashboards_list'),
    path('bi/dashboards/create/', views_bi.bi_dashboard_create, name='bi_dashboard_create'),
    path('bi/dashboards/<int:pk>/edit/', views_bi.bi_dashboard_edit, name='bi_dashboard_edit'),
    path('bi/dashboards/<int:dashboard_id>/widget/create/', views_bi.bi_widget_create, name='bi_widget_create'),
    path('bi/kpi/', views_bi.bi_kpi_dashboard, name='bi_kpi_dashboard'),
    path('bi/kpi/create/', views_bi.bi_kpi_create, name='bi_kpi_create'),
    path('bi/reports/', views_bi.bi_reports, name='bi_reports'),
    path('bi/reports/<int:pk>/generate/', views_bi.bi_report_generate, name='bi_report_generate'),
    path('bi/api/', views_bi.bi_analytics_api, name='bi_analytics_api'),
    path('bi/insights/', views_bi.bi_insights, name='bi_insights'),
    path('bi/forecast/', views_bi.bi_forecast, name='bi_forecast'),
    path('testing/', views_testing.test_dashboard, name='test_dashboard'),
    path('testing/projects/', views_testing.test_project_list, name='test_project_list'),
    path('testing/projects/create/', views_testing.test_project_create, name='test_project_create'),
    path('testing/suites/create/<int:project_id>/', views_testing.test_suite_create, name='test_suite_create'),
    path('testing/cases/', views_testing.test_case_list, name='test_case_list'),
    path('testing/cases/<int:suite_id>/', views_testing.test_case_list, name='test_case_list'),
    path('testing/cases/create/<int:suite_id>/', views_testing.test_case_create, name='test_case_create'),
    path('testing/cases/execute/<int:pk>/', views_testing.test_case_execute, name='test_case_execute'),
    path('testing/bugs/', views_testing.bug_list, name='bug_list'),
    path('testing/bugs/create/', views_testing.bug_create, name='bug_create'),
    path('testing/bugs/<int:pk>/update/', views_testing.bug_update_status, name='bug_update_status'),
    path('testing/reports/generate/', views_testing.test_report_generate, name='test_report_generate'),
    path('testing/reports/<int:pk>/', views_testing.test_report_view, name='test_report_view'),
    path('testing/plans/', views_testing.test_plan_list, name='test_plan_list'),
    path('testing/plans/create/', views_testing.test_plan_create, name='test_plan_create'),
    path('testing/plans/<int:pk>/', views_testing.test_plan_detail, name='test_plan_detail'),
    
   
    
    path('documents/', views_document.document_dashboard, name='document_dashboard'),
    path('documents/list/', views_document.document_list, name='document_list'),
    path('documents/upload/', views_document.document_upload, name='document_upload'),
    path('documents/<int:pk>/', views_document.document_detail, name='document_detail'),
    path('documents/<int:pk>/download/', views_document.document_download, name='document_download'),
    path('documents/<int:pk>/preview/', views_document.document_preview, name='document_preview'),
    path('documents/<int:pk>/delete/', views_document.document_delete, name='document_delete'),
    path('purchases/<int:pk>/', views_frontend.purchase_detail, name='purchase_detail'),
    path('profile/', views_frontend.profile_view, name='profile'),
    path('change-password/', 
     auth_views.PasswordChangeView.as_view(
         template_name='change_password.html',
         success_url='/change-password/done/'
     ), 
     name='change_password'),
     path('change-password/done/', 
     auth_views.PasswordChangeDoneView.as_view(
         template_name='change_password_done.html'
     ), 
     name='password_change_done'),
]
