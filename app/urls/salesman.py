"""URLs: Salesman: route, order, challan, wasooli (mobile pages + admin verify).

Pehle ye app/urls.py ka hissa tha; routes ki tarteeb bilkul wahi hai (app/urls/__init__.py mein jorte waqt).
"""
from django.urls import path
from ..customer import views_salesman
from ..views_frontend.pos_sales import salesman_collections as sm_collections_admin

urlpatterns = [
    # ---- Salesman Route Step 4: salesman ke mobile pages ----
    path('salesman/', views_salesman.route_today, name='sm_route_today'),
    path('salesman/offline/', views_salesman.offline_page, name='sm_offline'),
    path('salesman/offline/data/', views_salesman.offline_data, name='sm_offline_data'),
    path('salesman/offline/sync/', views_salesman.offline_sync, name='sm_offline_sync'),
    path('salesman/shops/', views_salesman.shops, name='sm_shops'),
    path('salesman/shop/<int:customer_id>/order/', views_salesman.new_order, name='sm_new_order'),
    path('salesman/shop/<int:customer_id>/cart/add/', views_salesman.cart_add, name='sm_cart_add'),
    path('salesman/shop/<int:customer_id>/cart/update/', views_salesman.cart_update, name='sm_cart_update'),
    path('salesman/shop/<int:customer_id>/cart/remove/<int:product_id>/', views_salesman.cart_remove, name='sm_cart_remove'),
    path('salesman/shop/<int:customer_id>/place-order/', views_salesman.place_order, name='sm_place_order'),
    path('salesman/shop/<int:customer_id>/no-order/', views_salesman.no_order, name='sm_no_order'),
    path('salesman/order-sent/<int:order_id>/', views_salesman.order_sent, name='sm_order_sent'),
    path('salesman/orders/', views_salesman.my_orders, name='sm_my_orders'),
    path('salesman/orders/<int:order_id>/', views_salesman.order_detail, name='sm_order_detail'),
    # ---- Salesman Route Step 6: meri deliveries + challan print ----
    path('salesman/deliveries/', views_salesman.deliveries, name='sm_deliveries'),
    path('salesman/challan/<int:challan_id>/print/', views_salesman.challan_print, name='sm_challan_print'),
    # ---- Salesman item 3: wasooli + rasid ----
    path('salesman/shop/<int:customer_id>/check-in/', views_salesman.check_in, name='sm_check_in'),
    path('salesman/shop/<int:customer_id>/collect/', views_salesman.collect_payment, name='sm_collect'),
    path('salesman/collections/', views_salesman.my_collections, name='sm_collections'),
    path('salesman/collections/<int:collection_id>/receipt/', views_salesman.collection_receipt, name='sm_collection_receipt'),
    path('salesman-collections/', sm_collections_admin.collections_admin, name='sm_collections_admin'),
    path('salesman-collections/<int:pk>/verify/', sm_collections_admin.collection_verify, name='sm_collection_verify'),
    path('salesman-collections/<int:pk>/reject/', sm_collections_admin.collection_reject, name='sm_collection_reject'),
    path('salesman-collections/<int:pk>/receipt/', sm_collections_admin.collection_receipt_admin, name='sm_collection_admin_receipt'),
]
