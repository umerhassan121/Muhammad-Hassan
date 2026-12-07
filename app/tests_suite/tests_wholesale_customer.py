"""
Wholesale Step 1: Customer ke naye fields aur credit_used / credit_available.

Run:  python manage.py test app.tests_suite.tests_wholesale_customer

NOTE: Django project is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye. Agar setUp ki kisi
line par field ka naam alag nikle to wahan theek kar lein; assertions ke number haath se nikale hain.

Fixture:  2 products, har ek se 2 units x Rs100  -> 1 sale, 2 items, kul 400, paid 100
          => invoice ka baqi 300  (2 items hone ki wajah se paid dobara gina jaye to 200 aata hai - ghalat)
"""
from decimal import Decimal

from django.test import TestCase

from app.models import (Customer, Inventory, Product, Sale, SaleItem, SaleOrder, SaleOrderItem,
                        StockBatch, Warehouse)

D = Decimal


class WholesaleCustomerTests(TestCase):
    def setUp(self):
        self.wh = Warehouse.objects.create(name='Main')
        self.p1 = Product.objects.create(name='Urea')
        self.p2 = Product.objects.create(name='DAP')
        for p in (self.p1, self.p2):
            StockBatch.add_batch(p, 20, 60, warehouse=self.wh)
            Inventory.update_stock(p, 20, self.wh)
        self.cust = Customer.objects.create(name='Small Shop', customer_code='W-001')

    def test_new_fields_default_to_retail_no_limit(self):
        c = Customer.objects.create(name='Walk-in', customer_code='R-001')
        self.assertEqual(c.customer_type, 'retail')
        self.assertFalse(c.is_wholesale)
        self.assertEqual(c.credit_limit, D('0.00'))
        self.assertEqual(c.credit_days, 0)
        self.assertEqual(c.shop_name, '')

    def test_no_limit_means_available_is_none(self):
        self.assertIsNone(self.cust.credit_available())

    def test_invoice_with_two_items_counts_paid_once(self):
        sale = Sale.objects.create(warehouse=self.wh, customer=self.cust, paid=D('100'))
        SaleItem.objects.create(sale=sale, product=self.p1, qty=2, price=D('100'))
        SaleItem.objects.create(sale=sale, product=self.p2, qty=2, price=D('100'))
        self.assertEqual(self.cust.credit_used(), D('300.00'))

    def test_open_order_counts_until_cancelled(self):
        order = SaleOrder.objects.create(customer=self.cust, warehouse=self.wh, status='confirmed',
                                         advance_payment=D('50'))
        SaleOrderItem.objects.create(order=order, product=self.p1, qty=10, price=D('100'))   # 1000 - 50
        self.assertEqual(self.cust.credit_used(), D('950.00'))
        order.status = 'cancelled'
        order.save()
        self.assertEqual(self.cust.credit_used(), D('0.00'))

    def test_available_is_limit_minus_used_and_never_negative(self):
        self.cust.customer_type = 'wholesale'
        self.cust.credit_limit = D('1000')
        self.cust.save()
        order = SaleOrder.objects.create(customer=self.cust, warehouse=self.wh, status='pending')
        SaleOrderItem.objects.create(order=order, product=self.p1, qty=4, price=D('100'))     # 400
        self.assertEqual(self.cust.credit_available(), D('600.00'))
        SaleOrderItem.objects.create(order=order, product=self.p2, qty=15, price=D('100'))    # +1500
        self.assertEqual(self.cust.credit_available(), D('0.00'))
