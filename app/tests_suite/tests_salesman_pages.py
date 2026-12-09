"""Salesman Route Step 4: salesman ke mobile pages (Aaj ka Route, cart, order, 'Order nahi', mere orders).

Run:  python manage.py test app.tests_suite.tests_salesman_pages
"""
from decimal import Decimal as D

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from app.models import (Customer, Inventory, Product, SaleOrder, StockBatch, Warehouse,
                        WholesalePrice)
from app.models.trade.routes import Route, RouteStop, RouteVisit

ALL_DAYS = 'mon,tue,wed,thu,fri,sat,sun'      # test kisi bhi din chale, route aaj ka ho


class SalesmanPagesTests(TestCase):
    def setUp(self):
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 100, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 100, self.wh)
        for q, price in ((1, '100'), (10, '90'), (50, '85')):
            WholesalePrice.objects.create(product=self.p, min_qty=q, price=D(price))
        grp, _ = Group.objects.get_or_create(name='Salesman')
        self.sm = User.objects.create_user('sm', password='x')
        self.other = User.objects.create_user('sm2', password='x')
        self.sm.groups.add(grp)
        self.other.groups.add(grp)

        def shop(code, kind='wholesale'):
            return Customer.objects.create(name=code, customer_code=code, customer_type=kind,
                                           shop_name='Dukan ' + code)
        self.s1, self.s2, self.s3 = shop('W1'), shop('W2'), shop('W3')
        self.outside, self.retail = shop('W9'), shop('R1', 'retail')
        self.route = Route.objects.create(name='Saddar', salesman=self.sm, days=ALL_DAYS)
        for i, s in enumerate((self.s1, self.s2, self.s3), 1):
            RouteStop(route=self.route, customer=s, sequence=i).save()
        self.route2 = Route.objects.create(name='Other', salesman=self.other, days=ALL_DAYS)
        self.o_shop = shop('O1')
        RouteStop(route=self.route2, customer=self.o_shop, sequence=1).save()
        self.client.login(username='sm', password='x')

    # ---- helpers
    def add(self, shop, qty=10):
        return self.client.post(reverse('sm_cart_add', args=[shop.pk]),
                                {'product_id': self.p.pk, 'qty': qty})

    def send(self, shop, qty=10):
        self.add(shop, qty)
        return self.client.post(reverse('sm_place_order', args=[shop.pk]))

    # ---- Aaj ka Route
    def test_route_shows_only_own_shops_in_order(self):
        r = self.client.get(reverse('sm_route_today'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual([row['shop'] for row in r.context['rows']], [self.s1, self.s2, self.s3])
        self.assertNotContains(r, 'Dukan O1')
        self.assertTrue(r.context['rows'][0]['is_next'])
        self.assertEqual(r.context['summary']['total'], 3)

    def test_no_route_today_message(self):
        Route.objects.filter(pk=self.route.pk).update(days='')
        r = self.client.get(reverse('sm_route_today'))
        self.assertContains(r, 'No route today')

    def test_login_required(self):
        self.client.logout()
        for name in ('sm_route_today', 'sm_shops', 'sm_my_orders'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

    def test_user_without_permission_denied(self):
        User.objects.create_user('nobody', password='x')
        self.client.login(username='nobody', password='x')
        self.assertEqual(self.client.get(reverse('sm_route_today')).status_code, 403)

    # ---- cart
    def test_cart_add_update_remove(self):
        self.add(self.s1, 5)
        self.add(self.s1, 5)
        cart = self.client.session['sm_cart_%s' % self.s1.pk]
        self.assertEqual(cart[str(self.p.pk)]['quantity'], 10)
        self.assertNotIn('wh_cart', self.client.session)
        self.client.post(reverse('sm_cart_update', args=[self.s1.pk]),
                         {'product_id': self.p.pk, 'qty': 50})
        self.assertEqual(self.client.session['sm_cart_%s' % self.s1.pk][str(self.p.pk)]['quantity'], 50)
        r = self.client.get(reverse('sm_new_order', args=[self.s1.pk]))
        self.assertEqual(r.context['subtotal'], D('4250'))          # 50 x 85 (tier)
        self.client.post(reverse('sm_cart_remove', args=[self.s1.pk, self.p.pk]))
        self.assertEqual(self.client.session['sm_cart_%s' % self.s1.pk], {})

    def test_bad_qty_not_added(self):
        self.add(self.s1, 0)
        self.assertNotIn('sm_cart_%s' % self.s1.pk, self.client.session)

    def test_credit_warning_on_cart(self):
        Customer.objects.filter(pk=self.s1.pk).update(credit_limit=D('500'))
        self.add(self.s1, 10)                                      # 900 > 500
        r = self.client.get(reverse('sm_new_order', args=[self.s1.pk]))
        self.assertContains(r, 'The credit limit will be exceeded')

    # ---- order bhejna
    def test_place_order_pending_and_visit_ordered(self):
        r = self.send(self.s1)
        order = SaleOrder.objects.get()
        self.assertRedirects(r, reverse('sm_order_sent', args=[order.pk]))
        self.assertEqual((order.status, order.order_source, order.salesman),
                         ('pending', 'salesman', self.sm))
        self.assertEqual(self.client.session['sm_cart_%s' % self.s1.pk], {})
        rows = self.client.get(reverse('sm_route_today')).context['rows']
        self.assertEqual([x['status'] for x in rows], ['ordered', 'pending', 'pending'])
        self.assertTrue(rows[1]['is_next'])                         # agli dukan samne

    def test_order_sent_page_has_next_shop(self):
        self.send(self.s1)
        order = SaleOrder.objects.get()
        r = self.client.get(reverse('sm_order_sent', args=[order.pk]))
        self.assertEqual(r.context['next_shop'], self.s2)
        self.assertContains(r, 'Order sent to the admin for approval')

    def test_over_stock_order_fails_visit_unchanged(self):
        r = self.send(self.s1, qty=101)
        self.assertRedirects(r, reverse('sm_new_order', args=[self.s1.pk]))
        self.assertEqual(SaleOrder.objects.count(), 0)
        self.assertEqual(RouteVisit.objects.count(), 0)

    def test_empty_cart_cannot_place(self):
        self.client.post(reverse('sm_place_order', args=[self.s1.pk]))
        self.assertEqual(SaleOrder.objects.count(), 0)

    # ---- route se bahar: 404
    def test_outside_and_other_route_shops_404(self):
        for shop in (self.outside, self.o_shop, self.retail):
            for name in ('sm_new_order',):
                self.assertEqual(self.client.get(reverse(name, args=[shop.pk])).status_code, 404)
            self.assertEqual(self.add(shop).status_code, 404)
            self.assertEqual(self.client.post(reverse('sm_place_order', args=[shop.pk])).status_code, 404)
            self.assertEqual(self.client.post(reverse('sm_no_order', args=[shop.pk])).status_code, 404)

    # ---- Order nahi
    def test_no_order_marked_and_counted(self):
        self.client.post(reverse('sm_no_order', args=[self.s2.pk]), {'note': 'Dukan band'})
        self.send(self.s1)
        r = self.client.get(reverse('sm_route_today'))
        s = r.context['summary']
        self.assertEqual((s['total'], s['ordered'], s['no_order'], s['pending'], s['done']),
                         (3, 1, 1, 1, 2))
        self.assertEqual(s['order_total'], D('900'))
        self.assertEqual(RouteVisit.objects.get(customer=self.s2).note, 'Dukan band')

    def test_no_order_refused_after_order(self):
        self.send(self.s1)
        self.client.post(reverse('sm_no_order', args=[self.s1.pk]))
        self.assertEqual(RouteVisit.objects.get(customer=self.s1).status, 'ordered')

    # ---- mere orders
    def test_my_orders_status_and_reject_reason(self):
        self.send(self.s1)
        order = SaleOrder.objects.get()
        r = self.client.get(reverse('sm_my_orders'))
        self.assertContains(r, 'Pending')
        SaleOrder.objects.filter(pk=order.pk).update(status='cancelled', reject_reason='Credit kam')
        r = self.client.get(reverse('sm_my_orders'))
        self.assertContains(r, 'Rejected')
        self.assertContains(r, 'Credit kam')
        d = self.client.get(reverse('sm_order_detail', args=[order.pk]))
        self.assertContains(d, 'Credit kam')

    def test_other_salesman_order_detail_404(self):
        self.send(self.s1)
        order = SaleOrder.objects.get()
        self.client.logout()
        self.client.login(username='sm2', password='x')
        self.assertEqual(self.client.get(reverse('sm_order_detail', args=[order.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('sm_order_sent', args=[order.pk])).status_code, 404)
        self.assertEqual(len(self.client.get(reverse('sm_my_orders')).context['page_obj']), 0)

    def test_shops_page_search(self):
        r = self.client.get(reverse('sm_shops'), {'q': 'W2'})
        self.assertEqual([s.pk for s in r.context['page_obj']], [self.s2.pk])
