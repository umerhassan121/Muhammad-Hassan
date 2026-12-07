"""
Wholesale Step 5: wholesale portal (catalog, cart, order, my orders).

Run:  python manage.py test app.tests_suite.tests_wholesale_portal

NOTE: Django project is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye. Agar setUp ki kisi
line par field ka naam alag nikle (jaise CustomerProfile ki zaroori fields) to wahan theek kar lein.
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from app.models import (Customer, CustomerProfile, Inventory, Product, SaleOrder, StockBatch,
                        Warehouse, WholesalePrice)

D = Decimal


class WholesalePortalTests(TestCase):
    def setUp(self):
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 100, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 100, self.wh)
        for q, price in ((1, '100'), (10, '90'), (50, '85')):
            WholesalePrice.objects.create(product=self.p, min_qty=q, price=D(price))
        self.shop = self.make_customer('W-001', 'wholesale', 'shop1')
        self.other = self.make_customer('W-002', 'wholesale', 'shop2')
        self.retail = self.make_customer('R-001', 'retail', 'walkin')

    def make_customer(self, code, ctype, username):
        cust = Customer.objects.create(name=username, customer_code=code, customer_type=ctype)
        user = User.objects.create_user(username, password='x')
        CustomerProfile.objects.create(customer=cust, user=user)
        return user

    def login(self, user):
        self.client.force_login(user)

    def add(self, qty):
        return self.client.post(reverse('wh_cart_add'), {'product_id': self.p.pk, 'qty': qty})

    # ---- access
    def test_anonymous_and_retail_redirected(self):
        self.assertEqual(self.client.get(reverse('wh_catalog')).status_code, 302)
        self.login(self.retail)
        for name in ('wh_catalog', 'wh_cart', 'wh_my_orders'):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302)
            self.assertEqual(r.url, reverse('shop_home'))

    def test_wholesale_customer_sees_catalog_with_tiers(self):
        self.login(self.shop)
        r = self.client.get(reverse('wh_catalog'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Urea')
        self.assertContains(r, '10+')

    # ---- cart
    def test_cart_uses_own_session_key(self):
        self.login(self.shop)
        self.add(10)
        s = self.client.session
        self.assertIn('wh_cart', s)
        self.assertFalse(s.get('cart'))                       # retail cart ko haath nahi lagaya
        r = self.client.get(reverse('wh_cart'))
        self.assertContains(r, '900')                         # 10 x 90

    def test_bad_qty_rejected(self):
        self.login(self.shop)
        for bad in ('0', '-5', 'abc', 'nan', ''):
            self.add(bad)
        self.assertFalse(self.client.session.get('wh_cart'))

    # ---- order
    def test_place_order_creates_pending_wholesale_order(self):
        self.login(self.shop)
        self.add(60)
        r = self.client.post(reverse('wh_place_order'))
        order = SaleOrder.objects.get()
        self.assertEqual(r.url, reverse('wh_order_sent', args=[order.pk]))
        self.assertEqual(order.order_source, 'wholesale_portal')
        self.assertEqual(order.status, 'pending')
        self.assertIsNone(order.vendor)
        self.assertEqual(order.payment_method, 'credit')
        self.assertEqual(order.delivery_fee, D('0.00'))
        item = order.items.get()
        self.assertEqual(item.price, D('85.00'))              # 50+ ka rate
        self.assertEqual(self.client.session.get('wh_cart'), {})

    def test_over_stock_blocked(self):
        self.login(self.shop)
        self.add(150)
        self.client.post(reverse('wh_place_order'))
        self.assertEqual(SaleOrder.objects.count(), 0)

    def test_over_credit_limit_blocked(self):
        c = self.shop.customer_profile.customer
        c.credit_limit = D('500')
        c.save()
        self.login(self.shop)
        self.add(10)                                          # 900 > 500
        self.client.post(reverse('wh_place_order'))
        self.assertEqual(SaleOrder.objects.count(), 0)

    # ---- apna data
    def test_cannot_open_other_customers_order(self):
        self.login(self.other)
        self.add(5)
        self.client.post(reverse('wh_place_order'))
        order = SaleOrder.objects.get()
        self.client.logout()
        self.login(self.shop)
        self.assertEqual(self.client.get(reverse('wh_order_detail', args=[order.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('wh_order_sent', args=[order.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse('wh_my_orders')), order.order_no)

    def test_order_visible_to_admin_flow(self):
        self.login(self.shop)
        self.add(5)
        self.client.post(reverse('wh_place_order'))
        from app.utils.order_approval import approve_order
        order = SaleOrder.objects.get()
        approve_order(order, User.objects.create_user('boss', password='x'))
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')
