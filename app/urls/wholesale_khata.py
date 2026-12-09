"""URLs: Wholesale khata / udhaar.

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from ..customer import views_wholesale
from app import views_frontend

urlpatterns = [
    # Step 8: udhaar / khata
    path('wholesale/khata/', views_wholesale.my_khata, name='wh_khata'),
    path('wholesale/khata/statement/', views_wholesale.my_statement, name='wh_statement'),
    path('reports/overdue-invoices/', views_frontend.overdue_invoices_report, name='overdue_invoices_report'),
    path('customers/<int:pk>/khata-statement/', views_frontend.customer_statement_print, name='customer_statement_print'),
]
