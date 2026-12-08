"""Salesman Route Step 6: challan maal ke sath (print, 2 copy, salesman ki Meri Deliveries).

Run:  python manage.py test app.tests_suite.tests_salesman_challan

NOTE: Django project is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye. Agar setUp ki kisi
line par field ka naam alag nikle to wahan theek kar lein.
"""
from decimal import Decimal as D

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from app.models import (Customer, DeliveryChallan, Inventory, Product, SaleOrder, SaleOrderItem,
                        StockBatch, Vehicle, Warehouse)
from app.models.trade.routes import Route, RouteStop
from app.utils.challan_dispatch import create_challan

ALL_DAYS = 'mon,tue,wed,thu,fri,sat,sun'


class SalesmanChallanTests(TestCase):
    def setUp(self):
        self.boss = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 500, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 500, self.wh)
        grp, _ = Group.objects.get_or_create(name='Salesman')
        self.sm = User.objects.create_user('sm', password='x', first_name='Ali', last_name='Raza')
        self.other = User.objects.create_user('sm2', password='x')
        self.sm.groups.add(grp)
        self.other.groups.add(grp)
        self.shop = Customer.objects.create(name='W1', customer_code='W1', customer_type='wholesale',
                                            shop_name='Khan Store', address='Saddar Road')
        self.o_shop = Customer.objects.create(name='W2', customer_code='W2', customer_type='wholesale')
        self.route = Route.objects.create(name='Saddar Route', salesman=self.sm, days=ALL_DAYS)
        RouteStop(route=self.route, customer=self.shop, sequence=1).save()
        self.route2 = Route.objects.create(name='Other Route', salesman=self.other, days=ALL_DAYS)
        RouteStop(route=self.route2, customer=self.o_shop, sequence=1).save()
        self.van = Vehicle.objects.create(name='Suzuki', vehicle_no='LHR 1234', driver_name='Bilal',
                                          driver_phone='0300111')
        self.order = self._order(self.shop, self.sm, self.route)
        self.o_order = self._order(self.o_shop, self.other, self.route2)

    def _order(self, shop, salesman, route):
        o = SaleOrder.objects.create(customer=shop, warehouse=self.wh, status='confirmed',
                                     order_source='salesman', salesman=salesman, route=route)
        SaleOrderItem.objects.create(order=o, product=self.p, qty=100, price=D('85'))
        return o

    def _challan(self, order, qty, dispatch=True):
        return create_challan(order, self.boss, {self.p.pk: qty}, vehicle=self.van, dispatch=dispatch)

    # ---- admin print: salesman, route, 2 copy
    def test_admin_print_has_salesman_route_shop(self):
        c = self._challan(self.order, 100)
        self.client.login(username='boss', password='x')
        html = self.client.get(reverse('challan_print', args=[c.pk])).content.decode()
        for text in ('Khan Store', 'Saddar Road', 'LHR 1234', 'Bilal', 'Ali Raza', 'Saddar Route', self.order.order_no):
            self.assertIn(text, html)
        self.assertNotIn('Gari / Driver ki copy', html)          # default: 1 copy

    def test_two_copies(self):
        c = self._challan(self.order, 100)
        self.client.login(username='boss', password='x')
        html = self.client.get(reverse('challan_print', args=[c.pk]) + '?copies=2').content.decode()
        self.assertIn('Dukan ki copy', html)
        self.assertIn('Gari / Driver ki copy', html)
        self.assertEqual(html.count('DELIVERY CHALLAN'), 2)

    def test_non_salesman_challan_has_no_salesman_row(self):
        o = SaleOrder.objects.create(customer=self.shop, warehouse=self.wh, status='confirmed',
                                     order_source='wholesale_portal')
        SaleOrderItem.objects.create(order=o, product=self.p, qty=10, price=D('85'))
        c = self._challan(o, 10)
        self.client.login(username='boss', password='x')
        html = self.client.get(reverse('challan_print', args=[c.pk])).content.decode()
        self.assertNotIn('>Salesman<', html)

    def test_pdf_still_works_with_salesman(self):
        c = self._challan(self.order, 100)
        self.client.login(username='boss', password='x')
        r = self.client.get(reverse('generate_challan_pdf', args=[c.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')

    def test_detail_has_print_button_only_after_dispatch(self):
        c = self._challan(self.order, 100, dispatch=False)
        self.client.login(username='boss', password='x')
        self.assertNotContains(self.client.get(reverse('challan_detail', args=[c.pk])), 'maal ke sath')
        from app.utils.challan_dispatch import dispatch_challan
        dispatch_challan(c, self.boss)
        self.assertContains(self.client.get(reverse('challan_detail', args=[c.pk])), 'maal ke sath')

    # ---- partial delivery: har challan par apni qty aur baqi
    def test_partial_challans_show_own_qty_and_baqi(self):
        c1 = self._challan(self.order, 60)
        c2 = self._challan(self.order, 40)
        i1, i2 = c1.items.get(), c2.items.get()
        self.assertEqual((i1.qty, i1.pending_qty), (60, 40))
        self.assertEqual((i2.qty, i2.pending_qty), (40, 0))

    # ---- salesman: Meri Deliveries + print
    def test_salesman_sees_only_dispatched_own_challans(self):
        sent = self._challan(self.order, 60)
        self._challan(self.order, 40, dispatch=False)                # dispatch nahi hua
        theirs = self._challan(self.o_order, 100)
        self.client.login(username='sm', password='x')
        r = self.client.get(reverse('sm_deliveries'))
        self.assertEqual(r.status_code, 200)
        pks = [c.pk for c in r.context['page_obj']]
        self.assertEqual(pks, [sent.pk])
        self.assertNotIn(theirs.pk, pks)

    def test_salesman_prints_own_challan(self):
        c = self._challan(self.order, 100)
        self.client.login(username='sm', password='x')
        r = self.client.get(reverse('sm_challan_print', args=[c.pk]) + '?copies=2')
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        for text in ('Khan Store', 'Ali Raza', 'Saddar Route', 'LHR 1234', 'Meri Deliveries'):
            self.assertIn(text, html)

    def test_other_salesmans_challan_404(self):
        c = self._challan(self.o_order, 100)
        self.client.login(username='sm', password='x')
        self.assertEqual(self.client.get(reverse('sm_challan_print', args=[c.pk])).status_code, 404)

    def test_undispatched_challan_404_for_salesman(self):
        c = self._challan(self.order, 100, dispatch=False)
        self.client.login(username='sm', password='x')
        self.assertEqual(self.client.get(reverse('sm_challan_print', args=[c.pk])).status_code, 404)

    def test_shop_in_route_challan_visible_even_without_order_salesman(self):
        o = SaleOrder.objects.create(customer=self.shop, warehouse=self.wh, status='confirmed',
                                     order_source='wholesale_portal')
        SaleOrderItem.objects.create(order=o, product=self.p, qty=10, price=D('85'))
        c = self._challan(o, 10)
        self.client.login(username='sm', password='x')
        self.assertEqual(self.client.get(reverse('sm_challan_print', args=[c.pk])).status_code, 200)

    def test_salesman_cannot_use_admin_challan_pages(self):
        c = self._challan(self.order, 100)
        self.client.login(username='sm', password='x')
        for name in ('challan_print', 'challan_detail', 'generate_challan_pdf'):
            self.assertIn(self.client.get(reverse(name, args=[c.pk])).status_code, (302, 403))
        self.assertIn(self.client.get(reverse('challan_list')).status_code, (302, 403))

    def test_anonymous_and_retail_blocked(self):
        c = self._challan(self.order, 100)
        self.assertEqual(self.client.get(reverse('sm_deliveries')).status_code, 302)
        self.assertEqual(self.client.get(reverse('sm_challan_print', args=[c.pk])).status_code, 302)
        User.objects.create_user('nobody', password='x')
        self.client.login(username='nobody', password='x')
        self.assertIn(self.client.get(reverse('sm_deliveries')).status_code, (302, 403))
