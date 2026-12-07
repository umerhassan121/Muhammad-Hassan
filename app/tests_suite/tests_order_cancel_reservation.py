"""
Cancel par reserved stock wapas aaye + staff quick-status ke qaide.

Run:  python manage.py test app.tests_suite.tests_order_cancel_reservation
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from app.models import (Customer, Inventory, Product, SaleOrder, SaleOrderItem, Warehouse)


class CancelReservationTests(TestCase):
    def setUp(self):
        self.wh = Warehouse.objects.create(name='Main')
        self.customer = Customer.objects.create(name='Shop A', contact_number='03001112222')
        self.p1 = Product.objects.create(name='Rice')
        self.p2 = Product.objects.create(name='Sugar')
        Inventory.objects.create(product=self.p1, warehouse=self.wh, stock=100)
        Inventory.objects.create(product=self.p2, warehouse=self.wh, stock=100)
        self.order = SaleOrder.objects.create(customer=self.customer, warehouse=self.wh, status='pending')
        self.i1 = SaleOrderItem.objects.create(order=self.order, product=self.p1, qty=10,
                                               price=Decimal('50'), reserved=True)
        self.i2 = SaleOrderItem.objects.create(order=self.order, product=self.p2, qty=5,
                                               price=Decimal('40'), reserved=False)

    def reserved(self, product):
        return Inventory.objects.get(product=product, warehouse=self.wh).reserved_stock

    def test_reserve_then_cancel_gives_stock_back(self):
        self.assertEqual(self.reserved(self.p1), 10)
        self.order.status = 'cancelled'
        self.order.save()
        self.assertEqual(self.reserved(self.p1), 0)
        self.assertEqual(self.reserved(self.p2), 0)
        self.i1.refresh_from_db()
        self.assertFalse(self.i1.reserved)

    def test_saving_cancelled_order_twice_does_not_double_release(self):
        other = SaleOrder.objects.create(customer=self.customer, warehouse=self.wh, status='pending')
        SaleOrderItem.objects.create(order=other, product=self.p1, qty=7, price=Decimal('50'), reserved=True)
        self.assertEqual(self.reserved(self.p1), 17)
        self.order.status = 'cancelled'
        self.order.save()
        self.order.save()                       # dobara save: kuch nahi badalna chahiye
        self.assertEqual(self.reserved(self.p1), 7)

    def test_active_order_keeps_reservation(self):
        self.order.status = 'confirmed'
        self.order.save()
        self.assertEqual(self.reserved(self.p1), 10)


class QuickStatusRuleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('boss', 'b@x.com', 'secret12')
        self.client.login(username='boss', password='secret12')
        wh = Warehouse.objects.create(name='Main')
        cust = Customer.objects.create(name='Shop A', contact_number='03001112222')
        self.order = SaleOrder.objects.create(customer=cust, warehouse=wh, status='pending')

    def go(self, status):
        self.client.post(reverse('sale_order_quick_status', args=[self.order.pk, status]))
        self.order.refresh_from_db()

    def test_cannot_jump_to_invoiced(self):
        self.go('invoiced')
        self.assertEqual(self.order.status, 'pending')

    def test_normal_flow_works(self):
        for st in ('confirmed', 'processing', 'ready'):
            self.go(st)
            self.assertEqual(self.order.status, st)

    def test_cancelled_is_final(self):
        self.go('cancelled')
        self.go('confirmed')
        self.assertEqual(self.order.status, 'cancelled')
