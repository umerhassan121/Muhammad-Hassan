"""
Wholesale Step 4: approve_order / reject_order.

Run:  python manage.py test app.tests_suite.tests_order_approval

NOTE: Django project is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye. Agar setUp ki kisi
line par field ka naam alag nikle to wahan theek kar lein.
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from app.models import (Customer, Inventory, Product, SaleOrder, SaleOrderItem, StockBatch, Warehouse)
from app.utils.order_approval import ApprovalError, approve_order, reject_order

D = Decimal


class OrderApprovalTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('boss', password='x')
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 100, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 100, self.wh)
        self.cust = Customer.objects.create(name='Small Shop', customer_code='W-001',
                                            customer_type='wholesale')

    def make_order(self, qty=10, source='wholesale_portal', reserved=False, price='100'):
        order = SaleOrder.objects.create(customer=self.cust, warehouse=self.wh, status='pending',
                                         order_source=source)
        SaleOrderItem.objects.create(order=order, product=self.p, qty=qty, price=D(price), reserved=reserved)
        return order

    def test_approve_confirms_and_records_who(self):
        order = self.make_order()
        approve_order(order, self.user)
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')
        self.assertEqual(order.approved_by, self.user)
        self.assertIsNotNone(order.approved_at)

    def test_approve_blocked_when_stock_short(self):
        order = self.make_order(qty=150)
        with self.assertRaises(ApprovalError):
            approve_order(order, self.user)
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')

    def test_other_open_orders_count_against_stock(self):
        self.make_order(qty=95)                         # dusra pending order 95 le raha hai
        order = self.make_order(qty=10)
        with self.assertRaises(ApprovalError):
            approve_order(order, self.user)

    def test_approve_blocked_when_credit_exceeded(self):
        self.cust.credit_limit = D('500')
        self.cust.save()
        order = self.make_order(qty=10)                 # 1000 > 500
        with self.assertRaises(ApprovalError):
            approve_order(order, self.user)
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')

    def test_reject_cancels_saves_reason_and_releases_stock(self):
        order = self.make_order(qty=10, reserved=True)
        inv = Inventory.objects.get(product=self.p, warehouse=self.wh)
        self.assertEqual(inv.reserved_stock, 10)
        reject_order(order, self.user, 'Stock nahi')
        order.refresh_from_db()
        inv.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertEqual(order.reject_reason, 'Stock nahi')
        self.assertEqual(inv.reserved_stock, 0)

    def test_reject_needs_reason(self):
        order = self.make_order()
        with self.assertRaises(ApprovalError):
            reject_order(order, self.user, '   ')

    def test_only_pending_wholesale_portal_orders(self):
        retail = self.make_order(source='retail_portal')
        with self.assertRaises(ApprovalError):
            approve_order(retail, self.user)
        done = self.make_order()
        approve_order(done, self.user)
        with self.assertRaises(ApprovalError):
            approve_order(done, self.user)              # dobara approve nahi
        with self.assertRaises(ApprovalError):
            reject_order(done, self.user, 'late')

    def test_web_and_vendor_orders_marked_retail_portal(self):
        web = SaleOrder.objects.create(customer=self.cust, warehouse=self.wh, notes='🌐 WEB ORDER\nx')
        staff = SaleOrder.objects.create(customer=self.cust, warehouse=self.wh, notes='phone par')
        self.assertEqual(web.order_source, 'retail_portal')
        self.assertEqual(staff.order_source, 'staff')
