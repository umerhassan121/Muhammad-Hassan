"""Salesman Route Step 3: create_salesman_order aur mark_no_order.

Run:  python manage.py test app.tests_suite.tests_salesman_orders
"""
from decimal import Decimal as D

from django.contrib.auth.models import Group, User
from django.test import TestCase

from app.models import (Customer, Inventory, Product, SaleOrder, StockBatch, Warehouse,
                        WholesalePrice)
from app.models.trade.routes import Route, RouteStop, RouteVisit
from app.utils.salesman_orders import (SalesmanOrderError, create_salesman_order,
                                       mark_no_order)


class SalesmanOrderTests(TestCase):
    def setUp(self):
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 100, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 100, self.wh)
        for q, price in ((1, '100'), (10, '90'), (50, '85')):
            WholesalePrice.objects.create(product=self.p, min_qty=q, price=D(price))
        self.sm = User.objects.create_user('sm', password='x')
        self.sm.groups.add(Group.objects.get_or_create(name='Salesman')[0])
        self.shop = Customer.objects.create(name='S1', customer_code='W1', customer_type='wholesale')
        self.outside = Customer.objects.create(name='S2', customer_code='W2', customer_type='wholesale')
        self.route = Route.objects.create(name='Saddar', salesman=self.sm, days='mon')
        RouteStop(route=self.route, customer=self.shop, sequence=1).save()

    def order(self, qty=10, shop=None):
        return create_salesman_order(self.sm, shop or self.shop, [(self.p.pk, qty)])

    def assert_refused(self, **kwargs):
        with self.assertRaises(SalesmanOrderError):
            self.order(**kwargs)
        self.assertEqual(SaleOrder.objects.count(), 0)
        self.assertEqual(RouteVisit.objects.count(), 0)

    def test_good_order(self):
        o = self.order()
        self.assertEqual((o.status, o.order_source, o.salesman, o.route),
                         ('pending', 'salesman', self.sm, self.route))
        self.assertEqual(o.items.get().price, D('90'))
        self.assertEqual(self.shop.credit_used(), D('900'))
        visit = RouteVisit.objects.get()
        self.assertEqual((visit.status, visit.order), ('ordered', o))

    def test_same_uuid_makes_one_order(self):
        import uuid
        key = uuid.uuid4()
        first = create_salesman_order(self.sm, self.shop, [(self.p.pk, 10)], client_uuid=key)
        again = create_salesman_order(self.sm, self.shop, [(self.p.pk, 10)], client_uuid=key)
        self.assertEqual((first.pk, again.is_duplicate, SaleOrder.objects.count()), (again.pk, True, 1))

    def test_over_credit(self):
        Customer.objects.filter(pk=self.shop.pk).update(credit_limit=D('500'))
        self.assert_refused()

    def test_over_stock(self):
        self.assert_refused(qty=101)

    def test_outside_route(self):
        self.assert_refused(shop=self.outside)

    def test_duplicate_within_30_seconds(self):
        first = self.order()
        again = self.order()
        self.assertEqual(again.pk, first.pk)
        self.assertTrue(again.is_duplicate)
        self.assertEqual(SaleOrder.objects.count(), 1)

    def test_no_order(self):
        visit = mark_no_order(self.sm, self.shop, 'Dukan band')
        self.assertEqual((visit.status, visit.note), ('no_order', 'Dukan band'))
        self.order()                                   # baad mein order mil gaya
        with self.assertRaises(SalesmanOrderError):
            mark_no_order(self.sm, self.shop)
        self.assertEqual(RouteVisit.objects.get().status, 'ordered')
