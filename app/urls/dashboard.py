"""URLs: Dashboard, targets, products API, daily closing, installments, WhatsApp, notifications.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from app import views_frontend

urlpatterns = [
    
    # ============================================
    # DASHBOARD
    # ============================================
    path('', views_frontend.dashboard_view, name='dashboard'),
    
    # ============================================
    # TARGETS
    # ============================================
    path('targets/', views_frontend.target_dashboard, name='target_dashboard'),
    path('targets/add/', views_frontend.add_target, name='add_target'),
    

    # ============================================
    # PRODUCTS API
    # ============================================
    path('api/products-list/', views_frontend.products_list_api, name='products_list_api'),
    
    # ============================================
    # DAILY CLOSING
    # ============================================
    path('daily-closing/', views_frontend.daily_closing_index, name='daily_closing'),
    path('daily-closing/create/', views_frontend.daily_closing_create, name='daily_closing_create'),
    path('daily-closing/<int:pk>/', views_frontend.daily_closing_detail, name='daily_closing_detail'),
    path('daily-closing/<int:pk>/pdf/', views_frontend.daily_closing_pdf, name='daily_closing_pdf'),
    path('daily-closing/list/', views_frontend.daily_closing_list, name='daily_closing_list'),
    path('ajax/daily-closing-data/', views_frontend.daily_closing_data, name='daily_closing_data'),
    
    # ============================================
    # AJAX - PRODUCT ALIAS (Voice Search)
    # ============================================
    path('ajax/get-product-by-alias/', views_frontend.get_product_by_alias, name='get-product-by-alias'),
    path('ajax/create-product-alias/', views_frontend.create_product_alias, name='create-product-alias'),
    path('ajax/get-product-aliases/', views_frontend.get_product_aliases, name='get-product-aliases'),
    path('ajax/delete-product-alias/', views_frontend.delete_product_alias, name='delete-product-alias'),
    
    # ============================================
    # AJAX - BATCH SELLING PRICE
    # ============================================
    path('ajax/get-batch-selling-price/', views_frontend.get_batch_selling_price, name='get_batch_selling_price'),
    
    # ============================================
    # INSTALLMENT PLAN URLs
    # ============================================
    path('ajax/get-installment-plan/', views_frontend.get_installment_plan, name='get_installment_plan'),
    path('ajax/create-installment-sale/', views_frontend.create_installment_sale, name='create_installment_sale'),
    path('ajax/pay-emi/', views_frontend.pay_emi, name='pay_emi'),
    path('ajax/get-installment-details/', views_frontend.get_installment_details, name='get_installment_details'),
    path('ajax/get-available-plans/', views_frontend.get_available_plans, name='get_available_plans'),
    
    path('installments/', views_frontend.installment_list, name='installment_list'),
    path('installments/<int:pk>/', views_frontend.installment_detail, name='installment_detail'),
    path('installments/<int:pk>/pdf/', views_frontend.installment_pdf, name='installment_pdf'),
    path('installment/create/', views_frontend.installment_create, name='installment_create'),
    path('installment/edit/<int:pk>/', views_frontend.installment_plan_edit, name='installment_plan_edit'),
    path('installment/delete/<int:pk>/', views_frontend.installment_plan_delete, name='installment_plan_delete'),
    path('plans/', views_frontend.installment_plan_list, name='installment_plan_list'),
    
    path('certificate/<int:pk>/', views_frontend.share_certificate_view, name='share_certificate'),
    path('certificate/<int:pk>/download/', views_frontend.share_certificate_download, name='share_certificate_download'),
    path('certificates/bulk/', views_frontend.share_certificate_bulk, name='share_certificate_bulk'),
    path('certificates/list/', views_frontend.share_certificate_list, name='share_certificate_list'),
    
    # ============================================
    # WHATSAPP REMINDERS
    # ============================================
    path('whatsapp/reminders/', views_frontend.whatsapp_reminders_view, name='whatsapp_reminders'),
    path('whatsapp/emi-reminder/<int:installment_id>/', views_frontend.whatsapp_emi_reminder, name='whatsapp_emi_reminder'),
    path('whatsapp/installment-summary/<int:installment_id>/', views_frontend.whatsapp_installment_summary, name='whatsapp_installment_summary'),
    
    # ============================================
    # NOTIFICATION URLs
    # ============================================
    path('api/notifications/', views_frontend.get_notifications_api, name='api_notifications'),
    path('api/notifications/<int:pk>/mark-read/', views_frontend.mark_notification_read, name='mark_notification_read'),
    path('api/notifications/mark-all-read/', views_frontend.mark_all_notifications_read, name='mark_all_read'),
    path('api/notifications/mark-category-read/', views_frontend.mark_category_read, name='mark_category_read'),
    path('api/notifications/bulk/', views_frontend.notification_bulk_action, name='notification_bulk_action'),
    path('api/notifications/unread-count/', views_frontend.get_unread_count, name='unread_count'),
    path('api/notifications/categories/', views_frontend.get_notification_categories, name='notification_categories'),
    path('notifications/', views_frontend.notification_list_page, name='notification_list'),
    path('notifications/<int:pk>/delete/', views_frontend.delete_notification, name='delete_notification'),
    path('notifications/delete-all/', views_frontend.delete_all_notifications, name='delete_all_notifications'),
]
