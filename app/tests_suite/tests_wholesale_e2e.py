"""
Wholesale Step 9: poora flow start se end tak + security.

  wholesale customer -> catalog -> order -> credit check -> admin approve -> 2 challan alag gari se
  -> 2 invoice -> payment -> khata

Run:  python manage.py test app.tests_suite.tests_wholesale_e2e

NOTE: Django project is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye. Agar setUp ki kisi
line par field ka naam alag nikle (jaise CashBalance / PaymentMethod ki zaroori fields) to wahan theek kar lein;
asal cheez assertions hain.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.timezone import localdate

from app.models import (Customer, CustomerPayment, CustomerProfile, DeliveryChallan, Inventory, Product, Sale,
                        SaleOrder, StockBatch, Vehicle, Warehouse, WholesalePrice)

D = Decimal


def make_shop(code, username, ctype='wholesale', limit=0, days=0):
    cust = Customer.objects.create(name=username, customer_code=code, customer_type=ctype,
                                   credit_limit=D(limit), credit_days=days, contact_number='0300555000')
    user = User.objects.create_user(username, password='x')
    CustomerProfile.objects.create(customer=cust, user=user)
    return cust, user


class WholesaleBase(TestCase):
    def setUp(self):
        self.staff = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 200, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 200, self.wh)
        for q, price in ((1, '100'), (10, '90'), (50, '85')):
            WholesalePrice.objects.create(product=self.p, min_qty=q, price=D(price))
        self.shop, self.shop_user = make_shop('W-001', 'shop1', limit=50000, days=15)
        self.other, self.other_user = make_shop('W-002', 'shop2', limit=0, days=0)
        self.retail, self.retail_user = make_shop('R-001', 'walkin', ctype='retail')
        self.van_a = Vehicle.objects.create(name='Suzuki A', vehicle_no='LHR-1234',
                                            driver_name='Ali', driver_phone='0300111')
        self.van_b = Vehicle.objects.create(name='Hilux B', vehicle_no='LHR-5678',
                                            driver_name='Bilal', driver_phone='0300222')

    def stock(self):
        return Inventory.objects.get(product=self.p, warehouse=self.wh)

    def place_order(self, qty):
        self.client.force_login(self.shop_user)
        self.client.post(reverse('wh_cart_add'), {'product_id': self.p.pk, 'qty': qty})
        return self.client.post(reverse('wh_place_order'))


class WholesaleEndToEnd(WholesaleBase):
    def test_full_flow(self):
        # 1) catalog: tiers dikhein
        self.client.force_login(self.shop_user)
        r = self.client.get(reverse('wh_catalog'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Urea')

        # 2) order (100 qty -> 50+ tier = 85) credit limit ke andar
        self.place_order(100)
        order = SaleOrder.objects.get(customer=self.shop)
        self.assertEqual(order.order_source, 'wholesale_portal')
        self.assertEqual(order.status, 'pending')
        self.assertEqual(order.total_after_discount(), D('8500.00'))
        self.assertEqual(self.shop.credit_used(), D('8500.00'))        # khula order credit mein ginta hai

        # 3) staff approve
        self.client.force_login(self.staff)
        self.client.post(reverse('sale_order_approve', args=[order.pk]))
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')
        self.assertEqual(order.approved_by, self.staff)

        # 4) do challan, alag gari se (60 + 40), dono dispatch
        for van, qty in ((self.van_a, 60), (self.van_b, 40)):
            self.client.post(reverse('sale_order_create_challan', args=[order.pk]),
                             {'vehicle': van.pk, f'qty_{self.p.pk}': qty, 'dispatch_now': '1'})
        challans = list(DeliveryChallan.objects.filter(order=order).order_by('id'))
        self.assertEqual(len(challans), 2)
        self.assertEqual([c.vehicle for c in challans], [self.van_a, self.van_b])
        self.assertTrue(all(c.dispatched_at for c in challans))

        # customer ko gari ka number aur driver ka phone dikhe
        self.client.force_login(self.shop_user)
        r = self.client.get(reverse('wh_order_detail', args=[order.pk]))
        self.assertContains(r, '0300111')
        self.assertContains(r, '0300222')

        # 5) do invoice (har challan ka alag)
        self.client.force_login(self.staff)
        for c in challans:
            self.client.post(reverse('challan_convert_to_sale', args=[c.pk]))
        order.refresh_from_db()
        invoices = list(Sale.objects.filter(customer=self.shop).order_by('id'))
        self.assertEqual([s.bill_no for s in invoices], [f'INV-{order.order_no}-1', f'INV-{order.order_no}-2'])
        self.assertEqual([s.total_amount() for s in invoices], [D('5100.00'), D('3400.00')])
        self.assertEqual(order.status, 'invoiced')
        self.assertEqual(self.stock().stock, 100)                      # kul 100 kam
        for s in invoices:
            self.assertEqual(s.due_date, localdate() + timedelta(days=15))   # credit_days=15

        # 6) payment 3000 (purane invoice se pehle)
        self.client.post(reverse('customer_ledger_pay', args=[self.shop.pk]),
                         {'amount': '3000', 'payment_method': 'cash'})
        self.assertEqual(CustomerPayment.objects.filter(customer=self.shop).count(), 1)
        self.assertEqual(self.shop.adjusted_outstanding_balance(), D('5500.00'))

        # 7) khata: customer apna data dekhe, 5500 baqi, limit 50000 mein se
        self.client.force_login(self.shop_user)
        r = self.client.get(reverse('wh_khata'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['outstanding'], D('5500.00'))
        self.assertEqual(r.context['credit_available'], D('44500.00'))
        self.assertEqual(len(list(r.context['payments'])), 1)
        self.assertContains(r, f'INV-{order.order_no}-1')

    def test_over_limit_order_is_blocked(self):
        self.shop.credit_limit = D('5000')
        self.shop.save()
        self.place_order(100)                                          # 8500 > 5000
        self.assertFalse(SaleOrder.objects.filter(customer=self.shop).exists())

    def test_over_stock_order_is_blocked(self):
        self.place_order(500)                                          # stock sirf 200
        self.assertFalse(SaleOrder.objects.filter(customer=self.shop).exists())

    def test_reject_returns_reserved_stock(self):
        self.place_order(100)
        order = SaleOrder.objects.get(customer=self.shop)
        before = self.stock().reserved_stock
        self.client.force_login(self.staff)
        self.client.post(reverse('sale_order_reject', args=[order.pk]), {'reason': 'Stock nahi'})
        order.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertEqual(order.reject_reason, 'Stock nahi')
        self.assertLessEqual(self.stock().reserved_stock, before)
        self.assertEqual(self.stock().reserved_stock, 0)


class WholesaleSecurity(WholesaleBase):
    def make_order_for_shop(self, qty=100):
        self.place_order(qty)
        return SaleOrder.objects.get(customer=self.shop)

    def test_other_customer_cannot_see_my_order_or_challan(self):
        order = self.make_order_for_shop()
        self.client.force_login(self.staff)
        self.client.post(reverse('sale_order_approve', args=[order.pk]))
        self.client.post(reverse('sale_order_create_challan', args=[order.pk]),
                         {'vehicle': self.van_a.pk, f'qty_{self.p.pk}': 60, 'dispatch_now': '1'})
        self.client = Client()                        # staff ke session messages saaf
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(reverse('wh_order_detail', args=[order.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('wh_order_sent', args=[order.pk])).status_code, 404)
        r = self.client.get(reverse('wh_my_orders'))
        self.assertNotContains(r, order.order_no)

    def test_khata_never_shows_other_customers_data(self):
        order = self.make_order_for_shop()
        Sale.objects.create(warehouse=self.wh, customer=self.shop, bill_no='SHOP1-BILL', created_by=self.staff)
        self.client.force_login(self.other_user)
        for url in (reverse('wh_khata'), reverse('wh_statement')):
            r = self.client.get(url + f'?customer={self.shop.pk}&customer_id={self.shop.pk}&pk={self.shop.pk}')
            self.assertEqual(r.status_code, 200)
            self.assertNotContains(r, 'SHOP1-BILL')

    def test_retail_customer_and_anonymous_cannot_use_wholesale_pages(self):
        names = ('wh_catalog', 'wh_cart', 'wh_my_orders', 'wh_khata', 'wh_statement')
        for n in names:
            self.assertEqual(self.client.get(reverse(n)).status_code, 302, n)
        self.client.force_login(self.retail_user)
        for n in names:
            self.assertEqual(self.client.get(reverse(n)).status_code, 302, n)

    def test_customer_cannot_use_staff_actions(self):
        order = self.make_order_for_shop()
        self.client.force_login(self.shop_user)             # customer apna hi order approve karne ki koshish
        for name, args in (('sale_order_approve', [order.pk]), ('sale_order_reject', [order.pk]),
                           ('overdue_invoices_report', []), ('customer_statement_print', [self.shop.pk])):
            r = self.client.post(reverse(name, args=args), {'reason': 'x'})
            self.assertNotEqual(r.status_code, 200, name)
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')

    def test_anonymous_cannot_use_staff_actions(self):
        order = self.make_order_for_shop()
        self.client.logout()
        for name, args in (('sale_order_approve', [order.pk]), ('sale_order_quick_status', [order.pk, 'cancelled']),
                           ('sale_order_convert_invoice', [order.pk]), ('overdue_invoices_report', [])):
            r = self.client.post(reverse(name, args=args))
            self.assertEqual(r.status_code, 302, name)
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')

    def test_state_changing_urls_reject_get(self):
        order = self.make_order_for_shop()
        self.client.force_login(self.staff)
        for name, args in (('sale_order_quick_status', [order.pk, 'cancelled']),
                           ('sale_order_convert_invoice', [order.pk]),
                           ('sale_order_approve', [order.pk]), ('sale_order_reject', [order.pk])):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 405, name)
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')

    def test_csrf_enforced_on_wholesale_posts(self):
        order = self.make_order_for_shop()
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.staff)
        self.assertEqual(strict.post(reverse('sale_order_approve', args=[order.pk])).status_code, 403)
        strict.force_login(self.shop_user)
        self.assertEqual(strict.post(reverse('wh_place_order')).status_code, 403)
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')

    def test_customer_cannot_tamper_price_in_cart(self):
        self.client.force_login(self.shop_user)
        self.client.post(reverse('wh_cart_add'), {'product_id': self.p.pk, 'qty': 100, 'price': '1'})
        self.client.post(reverse('wh_place_order'), {'price': '1'})
        order = SaleOrder.objects.get(customer=self.shop)
        self.assertEqual(order.total_after_discount(), D('8500.00'))   # rate hamesha server se
