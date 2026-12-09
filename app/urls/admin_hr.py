"""URLs: Settings, user management, HR aur payroll.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend

urlpatterns = [
    
    # ============================================
    # SETTINGS
    # ============================================
    path('settings/', views_frontend.company_settings, name='company_settings'),
    
    # ============================================
    # USER MANAGEMENT (Roles)
    # ============================================
    path('users/', views_frontend.user_list, name='user_list'),
    path('users/create/', views_frontend.user_create, name='user_create'),
    path('users/<int:pk>/edit/', views_frontend.user_edit, name='user_edit'),
    path('users/<int:pk>/delete/', views_frontend.user_delete, name='user_delete'),
    path('users/<int:pk>/toggle-status/', views_frontend.user_toggle_status, name='user_toggle_status'),
    path('users/<int:pk>/reset-password/', views_frontend.user_reset_password, name='user_reset_password'),
    path('users/<int:pk>/activity/', views_frontend.user_activity, name='user_activity'),
    path('users/roles/create/', views_frontend.role_create, name='role_create'),
    path('users/roles/<int:pk>/delete/', views_frontend.role_delete, name='role_delete'),
    path('users/roles/builtin/<str:key>/delete/', views_frontend.role_delete_builtin, name='role_delete_builtin'),
    path('users/roles/builtin/<str:key>/restore/', views_frontend.role_restore_builtin, name='role_restore_builtin'),
    
    # ============================================
    # HR & STAFF MANAGEMENT
    # ============================================
    # Employees
    path('hr/employees/', views_frontend.employee_list, name='employee_list'),
    path('hr/employees/create/', views_frontend.employee_create, name='employee_create'),
    path('hr/employees/<int:pk>/', views_frontend.employee_detail, name='employee_detail'),
    path('hr/employees/<int:pk>/edit/', views_frontend.employee_edit, name='employee_edit'),
    path('hr/employees/<int:pk>/delete/', views_frontend.employee_delete, name='employee_delete'),
    
    # Attendance
    path('hr/attendance/mark/', views_frontend.attendance_mark, name='attendance_mark'),
    path('hr/attendance/today/', views_frontend.attendance_today, name='attendance_today'),
    path('hr/attendance/report/', views_frontend.attendance_report, name='attendance_report'),
    path('hr/attendance/employee/<int:pk>/', views_frontend.employee_attendance, name='employee_attendance'),
    path('ajax/attendance/save/', views_frontend.attendance_save, name='attendance_save'),
    
    # Leaves
    path('hr/leaves/', views_frontend.leave_list, name='leave_list'),
    path('hr/leaves/request/', views_frontend.leave_request, name='leave_request'),
    path('hr/leaves/request/<int:employee_id>/', views_frontend.leave_request, name='leave_request_for_employee'),
    path('hr/leaves/<int:pk>/approve/', views_frontend.leave_approve, name='leave_approve'),
    path('hr/leaves/<int:pk>/reject/', views_frontend.leave_reject, name='leave_reject'),
    
    # Payroll
    path('hr/payroll/', views_frontend.payroll_list, name='payroll_list'),
    path('hr/payroll/employee/<int:pk>/', views_frontend.employee_payroll, name='employee_payroll'),
    path('hr/payroll/add/<int:pk>/', views_frontend.payroll_add, name='payroll_add'),
    path('hr/payroll/<int:pk>/payslip/', views_frontend.payslip_generate, name='payslip_generate'),
]
