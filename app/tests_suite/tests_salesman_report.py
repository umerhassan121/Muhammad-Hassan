"""Salesman Route Step 7: report / target mein salesman orders aur route visit.

Run:  python manage.py test app.tests_suite.tests_salesman_report

NOTE: Django is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye.
"""
from datetime import timedelta
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils.timezone import localdate

from app.models import (Customer, Inventory, Product, SaleOrder, SaleOrderItem, SalesTarget,
                        StockBatch, Vehicle, Warehouse)
from app.models.trade.routes import Route, RouteStop, RouteVisit
from app.utils.challan_dispatch import create_challan
from app.utils.order_invoicing import invoice_challan
from app.utils.salesman_report import route_stats, sales_total, salesman_sales


class SalesmanReportTests(TestCase):
    def setUp(self):
        self.boss = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.sm = User.objects.create_user('sm', password='x')
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 500, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 500, self.wh)
        self.p2 = Product.objects.create(name='DAP')            # 2 lines: join se double ginti pakdi jaye
        StockBatch.add_batch(self.p2, 500, 60, warehouse=self.wh)
        Inventory.update_stock(self.p2, 500, self.wh)
        self.van = Vehicle.objects.create(name='Suzuki', vehicle_no='LHR 1')
        self.route = Route.objects.create(name='R', salesman=self.sm, days='mon')
        self.shops = []
        for i in range(1, 4):
            c = Customer.objects.create(name='W%d' % i, customer_code='W%d' % i, customer_type='wholesale')
            RouteStop(route=self.route, customer=c, sequence=i).save()
            self.shops.append(c)
        self.day = localdate()

    def _invoice(self, user):
        o = SaleOrder.objects.create(customer=self.shops[0], warehouse=self.wh, status='confirmed',
                                     order_source='salesman', salesman=self.sm, route=self.route)
        SaleOrderItem.objects.create(order=o, product=self.p, qty=10, price=D('85'))
        SaleOrderItem.objects.create(order=o, product=self.p2, qty=5, price=D('85'))
        challan = create_challan(o, self.boss, {self.p.pk: 10, self.p2.pk: 5}, vehicle=self.van, dispatch=True)
        return invoice_challan(challan, user)

    def test_invoice_counted_once_for_order_salesman_only(self):
        sale = self._invoice(self.boss)
        mine = list(salesman_sales([self.sm], self.day, self.day))
        self.assertEqual([s.pk for s in mine], [sale.pk])
        self.assertEqual(sales_total(mine), sale.total_amount())
        self.assertEqual(list(salesman_sales([self.boss], self.day, self.day)), [])

    def test_own_invoice_of_own_order_not_double(self):
        self._invoice(self.sm)
        self.assertEqual(len(salesman_sales([self.sm], self.day, self.day)), 1)

    def test_target_matches_report(self):
        sale = self._invoice(self.boss)
        t = SalesTarget.objects.create(target_type='salesman', salesman=self.sm, target_amount=D('10000'),
                                       start_date=self.day, end_date=self.day)
        self.assertEqual(t.achieved_amount(), sale.total_amount())

    def test_route_visits_and_date_range(self):
        for shop, status in zip(self.shops, ('ordered', 'ordered', 'no_order')):
            RouteVisit.objects.create(visit_date=self.day, route=self.route, customer=shop,
                                      salesman=self.sm, status=status)
        s = route_stats([self.sm], self.day, self.day)
        self.assertEqual((s['route_shops'], s['visited_shops'], s['ordered_shops']), (3, 3, 2))
        old = self.day - timedelta(days=10)
        self.assertEqual(route_stats([self.sm], old, old)['visited_shops'], 0)

    def test_report_page_lists_route_salesman(self):
        self.client.login(username='boss', password='x')
        r = self.client.get(reverse('salesman_performance_report'))
        self.assertEqual(r.status_code, 200)
        self.assertIn('sm', [row['employee_id'] for row in r.context['salesman_data']])

    def test_commission_on_invoice(self):
        from app.models.trade.routes import SalesmanCommissionRule
        from app.utils.salesman_report import compute_commission
        SalesmanCommissionRule.objects.create(percent=D('2'), applies_on='invoice', from_date=self.day)
        self._invoice(self.boss)
        self.assertEqual(compute_commission(self.sm, self.day, self.day)['commission'], D('25.50'))
