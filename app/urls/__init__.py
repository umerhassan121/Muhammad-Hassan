"""app/urls/ package: pehle ek bari app/urls.py thi (127 KB), ab topic ke hisaab se chhoti files.

Tarteeb bohat zaroori hai (Django pehla milta hua route chunta hai), is liye files neeche usi tarteeb mein judti hain
jis mein purani urls.py mein routes the. URL ke name= bilkul wahi hain, is liye templates mein url tag nahi tootay.
Naya route us file mein likhein jis ke topic mein aaye; nayi file banayein to neeche list mein sahi jagah par jorein.
"""
from django.urls import include, path

from . import (auth_portal, dashboard, purchase, sales, wholesale, salesman, wholesale_khata, parties, inventory, admin_hr, production, system, reports, shareholders, business_ops, security_tools, admin_misc, accounting_loans, terms_support, monthly_plans, operations_ai, storefront, vendor_portal, rider_portal, customer_account, vendor_support, customer_orders, pos_shop, extras)

urlpatterns = []
for _module in (
    auth_portal,
    dashboard,
    purchase,
    sales,
    wholesale,
    salesman,
    wholesale_khata,
    parties,
    inventory,
    admin_hr,
    production,
    system,
    reports,
    shareholders,
    business_ops,
    security_tools,
    admin_misc,
    accounting_loans,
    terms_support,
    monthly_plans,
    operations_ai,
    storefront,
    vendor_portal,
    rider_portal,
    customer_account,
    vendor_support,
    customer_orders,
    pos_shop,
    extras,
):
    urlpatterns += _module.urlpatterns

# Prfinal (B) ke API routes: sab se aakhir mein, taake koi purana route na chhooye
urlpatterns += [
     path('', include('app.urls_api')),
]
