"""
Salesman Route Step 8: poora flow start se end tak + security.

  admin route banaye -> salesman login -> Aaj ka Route -> pehli dukan par order -> Pending -> admin approve
  -> agli dukan 'Order nahi' -> challan dispatch (gari ke sath) -> challan print mein dukan, salesman, route
  -> invoice -> payment -> khata

Run:  python manage.py test app.tests_suite.tests_salesman_e2e

NOTE: Django project is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye. Agar setUp ki kisi
line par field ka naam alag nikle to wahan theek kar lein; asal cheez assertions hain.
"""
from decimal import Decimal
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.timezone import localdate

from app.models import (Customer, CustomerPayment, DeliveryChallan, Inventory, Product, Sale, SaleOrder,
                        StockBatch, Vehicle, Warehouse, WholesalePrice)
from app.models.trade.routes import Route, RouteStop, RouteVisit

D = Decimal
ALL_DAYS = 'mon,tue,wed,thu,fri,sat,sun'          # test kisi bhi din chale, route aaj ka ho


class SalesmanBase(TestCase):
    def setUp(self):
        self.boss = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 500, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 500, self.wh)
        for q, price in ((1, '100'), (10, '90'), (50, '85')):
            WholesalePrice.objects.create(product=self.p, min_qty=q, price=D(price))

        grp, _ = Group.objects.get_or_create(name='Salesman')
        self.sm = User.objects.create_user('sm', password='x', first_name='Ali', last_name='Raza')
        self.other_sm = User.objects.create_user('sm2', password='x')
        self.sm.groups.add(grp)
        self.other_sm.groups.add(grp)

        def shop(code, kind='wholesale', limit=50000, days=15):
            return Customer.objects.create(name=code, customer_code=code, customer_type=kind,
                                           shop_name='Dukan ' + code, address='Gali ' + code,
                                           credit_limit=D(limit), credit_days=days,
                                           contact_number='0300555000')
        self.s1, self.s2, self.s3 = shop('W1'), shop('W2'), shop('W3')        # salesman ke route ki dukanen
        self.outside = shop('W9')                                            # kisi route mein nahi
        self.o_shop = shop('O1')                                             # doosre salesman ki dukan
        self.retail = shop('R1', kind='retail', limit=0, days=0)
        self.route = Route.objects.create(name='Saddar Route', salesman=self.sm, days=ALL_DAYS)
        for i, s in enumerate((self.s1, self.s2, self.s3), 1):
            RouteStop(route=self.route, customer=s, sequence=i).save()
        self.route2 = Route.objects.create(name='Other Route', salesman=self.other_sm, days=ALL_DAYS)
        RouteStop(route=self.route2, customer=self.o_shop, sequence=1).save()

        self.van = Vehicle.objects.create(name='Suzuki', vehicle_no='LHR-1234',
                                          driver_name='Bilal', driver_phone='0300111')

    def as_user(self, username):
        self.client.logout()
        self.assertTrue(self.client.login(username=username, password='x'))

    def sm_send(self, shop, qty):
        """Salesman cart mein maal daal kar order bhejta hai."""
        self.as_user('sm')
        self.client.post(reverse('sm_cart_add', args=[shop.pk]), {'product_id': self.p.pk, 'qty': qty})
        return self.client.post(reverse('sm_place_order', args=[shop.pk]))

    def make_dispatched_challan(self, order, qty):
        self.as_user('boss')
        self.client.post(reverse('sale_order_create_challan', args=[order.pk]),
                         {'vehicle': self.van.pk, f'qty_{self.p.pk}': qty, 'dispatch_now': '1'})
        return DeliveryChallan.objects.filter(order=order).order_by('-id').first()


class SalesmanEndToEnd(SalesmanBase):
    def test_full_flow(self):
        # 1) salesman login -> Aaj ka Route: 3 dukanen tarteeb se, pehli 'agli'
        self.as_user('sm')
        r = self.client.get(reverse('sm_route_today'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual([row['shop'] for row in r.context['rows']], [self.s1, self.s2, self.s3])
        self.assertTrue(r.context['rows'][0]['is_next'])
        self.assertNotContains(r, 'Dukan O1')

        # 2) pehli dukan par order (100 qty -> 50+ tier = 85) -> Pending
        r = self.sm_send(self.s1, 100)
        order = SaleOrder.objects.get(customer=self.s1)
        self.assertRedirects(r, reverse('sm_order_sent', args=[order.pk]))
        self.assertEqual((order.status, order.order_source, order.salesman, order.route),
                         ('pending', 'salesman', self.sm, self.route))
        self.assertEqual(order.total_after_discount(), D('8500.00'))
        self.assertEqual(self.s1.credit_used(), D('8500.00'))            # khula order credit mein ginta hai
        self.assertEqual(RouteVisit.objects.get(customer=self.s1).status, 'ordered')

        # 3) admin ki list mein Pending salesman order, phir approve
        self.as_user('boss')
        r = self.client.get(reverse('sale_order_list'))
        self.assertEqual(r.status_code, 200)
        self.client.post(reverse('sale_order_approve', args=[order.pk]))
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')
        self.assertEqual(order.approved_by, self.boss)

        # 4) agli dukan par 'Order nahi'
        self.as_user('sm')
        rows = self.client.get(reverse('sm_route_today')).context['rows']
        self.assertTrue(rows[1]['is_next'])                              # dukan 2 samne
        self.client.post(reverse('sm_no_order', args=[self.s2.pk]), {'note': 'Dukan band'})
        s = self.client.get(reverse('sm_route_today')).context['summary']
        self.assertEqual((s['total'], s['ordered'], s['no_order'], s['pending']), (3, 1, 1, 1))
        self.assertEqual(s['order_total'], D('8500.00'))

        # 5) challan gari ke sath dispatch
        challan = self.make_dispatched_challan(order, 100)
        self.assertEqual(challan.vehicle, self.van)
        self.assertIsNotNone(challan.dispatched_at)

        # 6) challan print: dukan, address, gari, driver, salesman, route, order no
        html = self.client.get(reverse('challan_print', args=[challan.pk])).content.decode()
        for text in ('Dukan W1', 'Gali W1', 'LHR-1234', 'Bilal', 'Ali Raza', 'Saddar Route', order.order_no):
            self.assertIn(text, html)

        # salesman ki 'Meri Deliveries' mein bhi wohi challan, aur wo print bhi kar sake
        self.as_user('sm')
        r = self.client.get(reverse('sm_deliveries'))
        self.assertContains(r, order.order_no)
        r = self.client.get(reverse('sm_challan_print', args=[challan.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Saddar Route')

        # 7) invoice (challan se)
        self.as_user('boss')
        self.client.post(reverse('challan_convert_to_sale', args=[challan.pk]))
        order.refresh_from_db()
        sale = Sale.objects.get(customer=self.s1)
        self.assertEqual(sale.total_amount(), D('8500.00'))
        self.assertEqual(order.status, 'invoiced')
        self.assertEqual(sale.due_date, localdate() + timedelta(days=15))   # credit_days=15
        self.assertEqual(Inventory.objects.get(product=self.p, warehouse=self.wh).stock, 400)

        # 8) payment 3000 -> khata mein 5500 baqi
        self.client.post(reverse('customer_ledger_pay', args=[self.s1.pk]),
                         {'amount': '3000', 'payment_method': 'cash'})
        self.assertEqual(CustomerPayment.objects.filter(customer=self.s1).count(), 1)
        self.assertEqual(self.s1.adjusted_outstanding_balance(), D('5500.00'))

        # 9) report mein ye invoice salesman ke naam par ek hi baar
        from app.utils.salesman_report import route_stats, salesman_sales, sales_total
        today = localdate()
        mine = list(salesman_sales([self.sm], today, today))
        self.assertEqual([x.pk for x in mine], [sale.pk])
        self.assertEqual(sales_total(mine), D('8500.00'))
        st = route_stats([self.sm], today, today)
        self.assertEqual((st['route_shops'], st['visited_shops'], st['ordered_shops']), (3, 2, 1))

    def test_reject_returns_reserved_stock(self):
        self.sm_send(self.s1, 100)
        order = SaleOrder.objects.get(customer=self.s1)
        self.as_user('boss')
        self.client.post(reverse('sale_order_reject', args=[order.pk]), {'reason': 'Rate ghalat'})
        order.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertEqual(order.reject_reason, 'Rate ghalat')
        self.assertEqual(Inventory.objects.get(product=self.p, warehouse=self.wh).reserved_stock, 0)
        self.as_user('sm')
        self.assertContains(self.client.get(reverse('sm_my_orders')), 'Rate ghalat')

    def test_over_credit_and_over_stock_blocked(self):
        Customer.objects.filter(pk=self.s1.pk).update(credit_limit=D('5000'))
        self.sm_send(self.s1, 100)                                       # 8500 > 5000
        self.assertFalse(SaleOrder.objects.filter(customer=self.s1).exists())
        self.sm_send(self.s2, 600)                                       # stock sirf 500
        self.assertFalse(SaleOrder.objects.filter(customer=self.s2).exists())
        self.assertFalse(RouteVisit.objects.filter(status='ordered').exists())   # fail par visit na badle

    def test_client_cannot_tamper_price(self):
        self.as_user('sm')
        self.client.post(reverse('sm_cart_add', args=[self.s1.pk]),
                         {'product_id': self.p.pk, 'qty': 100, 'price': '1'})
        self.client.post(reverse('sm_place_order', args=[self.s1.pk]), {'price': '1'})
        order = SaleOrder.objects.get(customer=self.s1)
        self.assertEqual(order.total_after_discount(), D('8500.00'))     # rate hamesha server se


class SalesmanSecurity(SalesmanBase):
    def setUp(self):
        super().setUp()
        # doosre salesman ka order aur dispatched challan, jo self.sm ko na dikhe
        self.sm_send_other()

    def sm_send_other(self):
        self.as_user('sm2')
        self.client.post(reverse('sm_cart_add', args=[self.o_shop.pk]), {'product_id': self.p.pk, 'qty': 60})
        self.client.post(reverse('sm_place_order', args=[self.o_shop.pk]))
        self.o_order = SaleOrder.objects.get(customer=self.o_shop)
        self.as_user('boss')
        self.client.post(reverse('sale_order_approve', args=[self.o_order.pk]))
        self.o_challan = self.make_dispatched_challan(self.o_order, 60)

    def test_other_salesman_order_and_challan_404(self):
        self.as_user('sm')
        self.assertEqual(self.client.get(reverse('sm_order_detail', args=[self.o_order.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('sm_order_sent', args=[self.o_order.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('sm_challan_print', args=[self.o_challan.pk])).status_code, 404)
        r = self.client.get(reverse('sm_deliveries'))
        self.assertNotContains(r, self.o_order.order_no)
        self.assertNotContains(self.client.get(reverse('sm_my_orders')), self.o_order.order_no)

    def test_shop_outside_route_404(self):
        self.as_user('sm')
        for shop in (self.outside, self.o_shop, self.retail):
            self.assertEqual(self.client.get(reverse('sm_new_order', args=[shop.pk])).status_code, 404)
            self.assertEqual(self.client.post(reverse('sm_cart_add', args=[shop.pk]),
                                              {'product_id': self.p.pk, 'qty': 5}).status_code, 404)
            self.assertEqual(self.client.post(reverse('sm_place_order', args=[shop.pk])).status_code, 404)
            self.assertEqual(self.client.post(reverse('sm_no_order', args=[shop.pk])).status_code, 404)
        self.assertEqual(SaleOrder.objects.filter(customer__in=[self.outside, self.retail]).count(), 0)

    def test_undispatched_challan_not_shown_to_salesman(self):
        self.sm_send(self.s1, 100)
        order = SaleOrder.objects.get(customer=self.s1)
        self.as_user('boss')
        self.client.post(reverse('sale_order_approve', args=[order.pk]))
        self.client.post(reverse('sale_order_create_challan', args=[order.pk]),
                         {'vehicle': self.van.pk, f'qty_{self.p.pk}': 100})           # dispatch_now nahi
        challan = DeliveryChallan.objects.get(order=order)
        self.assertIsNone(challan.dispatched_at)
        self.as_user('sm')
        self.assertEqual(self.client.get(reverse('sm_challan_print', args=[challan.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse('sm_deliveries')), order.order_no)

    def test_salesman_cannot_approve_reject_or_create_challan(self):
        self.sm_send(self.s1, 100)
        order = SaleOrder.objects.get(customer=self.s1)
        self.as_user('sm')
        for name in ('sale_order_approve', 'sale_order_reject', 'sale_order_create_challan'):
            r = self.client.post(reverse(name, args=[order.pk]), {'reason': 'x', 'vehicle': self.van.pk,
                                                                  f'qty_{self.p.pk}': 100})
            self.assertIn(r.status_code, (302, 403), name)
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')
        self.assertFalse(DeliveryChallan.objects.filter(order=order).exists())
        # staff ka challan print / route admin bhi band
        self.assertIn(self.client.get(reverse('challan_print', args=[self.o_challan.pk])).status_code, (302, 403))
        self.assertIn(self.client.get(reverse('route_list')).status_code, (302, 403))

    def test_anonymous_redirected(self):
        self.client.logout()
        for name, args in (('sm_route_today', []), ('sm_shops', []), ('sm_my_orders', []),
                           ('sm_deliveries', []), ('sm_order_detail', [self.o_order.pk]),
                           ('sm_challan_print', [self.o_challan.pk]), ('sm_new_order', [self.s1.pk])):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 302, name)

    def test_retail_customer_and_plain_user_blocked(self):
        User.objects.create_user('walkin', password='x')                          # Salesman group nahi
        self.as_user('walkin')
        for name in ('sm_route_today', 'sm_shops', 'sm_my_orders', 'sm_deliveries'):
            self.assertIn(self.client.get(reverse(name)).status_code, (302, 403), name)
        self.assertIn(self.client.post(reverse('sm_place_order', args=[self.s1.pk])).status_code, (302, 403, 404))
        self.assertEqual(SaleOrder.objects.filter(customer=self.s1).count(), 0)

    def test_csrf_enforced_and_get_cannot_change_state(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.sm)
        self.assertEqual(strict.post(reverse('sm_place_order', args=[self.s1.pk])).status_code, 403)
        self.assertEqual(strict.post(reverse('sm_no_order', args=[self.s1.pk])).status_code, 403)
        self.as_user('sm')
        self.client.get(reverse('sm_no_order', args=[self.s1.pk]))
        self.assertFalse(RouteVisit.objects.filter(customer=self.s1, status='no_order').exists())


class SalesmanRegression(TestCase):
    """Naya salesman code purane flow ko na chhede: portal order ka source save par badle nahi."""

    def test_portal_and_staff_order_source_unchanged(self):
        wh = Warehouse.objects.create(name='Main')
        cust = Customer.objects.create(name='C', customer_code='C1', customer_type='wholesale')
        portal = SaleOrder.objects.create(customer=cust, warehouse=wh, order_source='wholesale_portal')
        sm_order = SaleOrder.objects.create(customer=cust, warehouse=wh, order_source='salesman')
        self.assertEqual(SaleOrder.objects.get(pk=portal.pk).order_source, 'wholesale_portal')
        self.assertEqual(SaleOrder.objects.get(pk=sm_order.pk).order_source, 'salesman')
        self.assertIsNone(portal.salesman)
        self.assertIsNone(portal.route)
