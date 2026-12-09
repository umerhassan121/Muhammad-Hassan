"""Salesman Step 5: chhote orders ka auto-approve (Settings > Salesman).

Run:  python manage.py test app.tests_suite.tests_salesman_auto_approve

NOTE: Django project (settings / manage.py) is zip mein nahi tha, is liye ye tests chalaye nahi gaye.
create_salesman_order auto-approve transaction.on_commit mein karta hai, is liye order banate waqt
captureOnCommitCallbacks(execute=True) chahiye (TestCase mein on_commit khud nahi chalta).
"""
from decimal import Decimal as D

from django.contrib.auth.models import Group, User
from django.test import TestCase

from app.models import (Customer, Inventory, Notification, Product, SaleOrder, StockBatch,
                        SystemSetting, Warehouse, WholesalePrice)
from app.models.trade.routes import Route, RouteStop
from app.utils.order_approval import ApprovalError, approve_order
from app.utils.salesman_orders import create_salesman_order


class SalesmanAutoApproveTests(TestCase):
    def setUp(self):
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 100, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 100, self.wh)
        for q, price in ((1, '100'), (10, '90'), (50, '85')):
            WholesalePrice.objects.create(product=self.p, min_qty=q, price=D(price))
        self.sm = User.objects.create_user('sm', password='x')
        self.sm.groups.add(Group.objects.get_or_create(name='Salesman')[0])
        self.admin = User.objects.create_superuser('root', 'r@x.com', 'x')
        self.shop = Customer.objects.create(name='S1', customer_code='W1', customer_type='wholesale')
        self.route = Route.objects.create(name='Saddar', salesman=self.sm, days='mon')
        RouteStop(route=self.route, customer=self.shop, sequence=1).save()

    def settings_on(self, limit='1000'):
        SystemSetting.set_value('salesman_auto_approve', True)
        SystemSetting.set_value('salesman_auto_approve_max', limit)

    def send(self, qty=10, between=None):
        """Order bhejo (qty 10 = Rs 900, qty 20 = Rs 1800) aur on_commit chalao. between: commit se pehle ka kaam."""
        with self.captureOnCommitCallbacks(execute=True):
            order = create_salesman_order(self.sm, self.shop, [(self.p.pk, qty)])
            if between:
                between()
        return SaleOrder.objects.get(pk=order.pk)

    def test_setting_off_stays_pending(self):
        order = self.send()
        self.assertEqual(order.status, 'pending')
        self.assertIsNone(order.approved_at)
        self.assertNotIn('AUTO APPROVED', order.notes)

    def test_default_without_any_setting_is_pending(self):
        self.assertEqual(SaleOrder.objects.count(), 0)
        self.assertEqual(self.send().status, 'pending')

    def test_on_and_under_limit_is_confirmed(self):
        self.settings_on('1000')
        order = self.send(qty=10)                          # Rs 900
        self.assertEqual(order.status, 'confirmed')
        self.assertIsNone(order.approved_by)
        self.assertIsNotNone(order.approved_at)
        self.assertIn('AUTO APPROVED', order.notes)

    def test_admin_is_told_and_salesman_notified(self):
        self.settings_on('1000')
        self.send()
        self.assertTrue(Notification.objects.filter(user=self.admin, title__contains='auto-approved').exists())
        self.assertTrue(Notification.objects.filter(user=self.sm, title__contains='approved').exists())
        # 'Waiting for approval' wali notification nahi jati
        self.assertFalse(Notification.objects.filter(user=self.admin, title__contains='New salesman order').exists())

    def test_exactly_the_limit_is_confirmed(self):
        self.settings_on('900')
        self.assertEqual(self.send(qty=10).status, 'confirmed')

    def test_over_limit_stays_pending_and_admin_gets_normal_notification(self):
        self.settings_on('1000')
        order = self.send(qty=20)                          # Rs 1800
        self.assertEqual(order.status, 'pending')
        self.assertTrue(Notification.objects.filter(user=self.admin, title__contains='New salesman order').exists())

    def test_limit_zero_means_nothing_is_approved(self):
        self.settings_on('0')
        self.assertEqual(self.send().status, 'pending')

    def test_credit_exceeded_at_approval_stays_pending(self):
        self.settings_on('1000')
        # order ban gaya (limit theek thi); commit se pehle limit ghat gayi: approve_order credit dobara dekhta hai
        order = self.send(between=lambda: Customer.objects.filter(pk=self.shop.pk).update(credit_limit=D('500')))
        self.assertEqual(order.status, 'pending')
        self.assertIsNone(order.approved_at)

    def test_stock_gone_at_approval_stays_pending(self):
        self.settings_on('1000')
        order = self.send(between=lambda: Inventory.objects.filter(product=self.p, warehouse=self.wh).update(stock=0))
        self.assertEqual(order.status, 'pending')

    def test_only_salesman_orders_can_auto_approve(self):
        order = create_salesman_order(self.sm, self.shop, [(self.p.pk, 10)])
        SaleOrder.objects.filter(pk=order.pk).update(order_source='wholesale_portal')
        with self.assertRaises(ApprovalError):
            approve_order(SaleOrder.objects.get(pk=order.pk), None, auto=True)
        self.assertEqual(SaleOrder.objects.get(pk=order.pk).status, 'pending')

    def test_manual_approval_still_blocks_self_approval(self):
        order = create_salesman_order(self.sm, self.shop, [(self.p.pk, 10)])
        with self.assertRaises(ApprovalError):
            approve_order(order, self.sm)
