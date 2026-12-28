"""Salesman item 3: dukan par wasooli + rasid.

Run:  python manage.py test app.tests_suite.tests_salesman_collections

NOTE: Django project (settings / manage.py) zip mein nahi tha, is liye ye tests chalaye nahi gaye.
"""
from decimal import Decimal as D

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.models import (Customer, CustomerPayment, Inventory, Notification, Product, Sale, SaleItem,
                        StockBatch, Warehouse)
from app.models.trade.routes import Route, RouteStop, SalesmanCollection
from app.utils.salesman_collections import (CollectionError, collection_totals, create_collection,
                                            reject_collection, verify_collection)


class SalesmanCollectionTests(TestCase):
    def setUp(self):
        self.boss = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.sm = User.objects.create_user('ali', password='x')
        self.sm.groups.add(Group.objects.get_or_create(name='Salesman')[0])
        self.route = Route.objects.create(name='R', salesman=self.sm, days='mon,tue,wed,thu,fri,sat,sun')
        self.shop = Customer.objects.create(name='Shop', customer_code='W-1', customer_type='wholesale')
        self.other = Customer.objects.create(name='Far', customer_code='W-2', customer_type='wholesale')
        RouteStop(route=self.route, customer=self.shop, sequence=1).save()
        # Dukan ka udhaar: 10000 ka bill, kuch paid nahi
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 500, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 500, self.wh)
        self.sale = Sale.objects.create(warehouse=self.wh, customer=self.shop, bill_no='B1', created_by=self.boss)
        SaleItem.objects.create(sale=self.sale, product=self.p, qty=100, price=D('100'))

    def outstanding(self):
        return Customer.objects.get(pk=self.shop.pk).adjusted_outstanding_balance()

    # ---- darj karna
    def test_collection_is_pending_and_ledger_untouched(self):
        before = self.outstanding()
        c = create_collection(self.sm, self.shop, '5000', 'cash', 'note')
        self.assertEqual(c.status, 'pending')
        self.assertEqual(c.route_id, self.route.pk)
        self.assertEqual(self.outstanding(), before)
        self.assertFalse(CustomerPayment.objects.filter(customer=self.shop).exists())

    def test_shop_outside_route_refused(self):
        with self.assertRaises(CollectionError):
            create_collection(self.sm, self.other, '100', 'cash')
        self.assertEqual(SalesmanCollection.objects.count(), 0)

    def test_negative_zero_and_garbage_amount_refused(self):
        for bad in ('-5', '0', '0.00', 'abc', '', 'nan', 'inf'):
            with self.assertRaises(CollectionError, msg=bad):
                create_collection(self.sm, self.shop, bad, 'cash')
        self.assertEqual(SalesmanCollection.objects.count(), 0)

    def test_bad_method_refused(self):
        with self.assertRaises(CollectionError):
            create_collection(self.sm, self.shop, '100', 'bitcoin')

    def test_duplicate_within_30_seconds_returns_same(self):
        a = create_collection(self.sm, self.shop, '700', 'cash')
        b = create_collection(self.sm, self.shop, '700', 'cash')
        self.assertEqual(a.pk, b.pk)
        self.assertTrue(b.is_duplicate)
        self.assertEqual(SalesmanCollection.objects.count(), 1)

    # ---- verify / reject
    def test_verify_creates_payment_and_reduces_outstanding(self):
        c = create_collection(self.sm, self.shop, '5000', 'cash')
        self.assertEqual(self.outstanding(), D('10000'))
        verify_collection(c, self.boss)
        c.refresh_from_db()
        self.assertEqual(c.status, 'verified')
        self.assertEqual(c.verified_by, self.boss)
        self.assertIsNotNone(c.payment_id)
        self.assertEqual(c.payment.amount, D('5000'))
        self.assertEqual(self.outstanding(), D('5000'))
        self.sale.refresh_from_db()
        self.assertEqual(self.sale.paid, D('5000'))
        self.assertTrue(Notification.objects.filter(user=self.sm).exists())

    def test_verify_twice_does_not_double_count(self):
        c = create_collection(self.sm, self.shop, '5000', 'cash')
        verify_collection(c, self.boss)
        with self.assertRaises(CollectionError):
            verify_collection(c, self.boss)
        self.assertEqual(CustomerPayment.objects.filter(customer=self.shop).count(), 1)
        self.assertEqual(self.outstanding(), D('5000'))

    def test_reject_leaves_ledger_unchanged(self):
        c = create_collection(self.sm, self.shop, '5000', 'cash')
        reject_collection(c, self.boss, 'Raqam ghalat')
        c.refresh_from_db()
        self.assertEqual((c.status, c.reject_reason), ('rejected', 'Raqam ghalat'))
        self.assertEqual(self.outstanding(), D('10000'))
        self.assertFalse(CustomerPayment.objects.filter(customer=self.shop).exists())
        with self.assertRaises(CollectionError):
            verify_collection(c, self.boss)

    def test_reject_needs_reason(self):
        c = create_collection(self.sm, self.shop, '5000', 'cash')
        with self.assertRaises(CollectionError):
            reject_collection(c, self.boss, '   ')
        c.refresh_from_db()
        self.assertEqual(c.status, 'pending')

    def test_salesman_cannot_verify_own_collection(self):
        c = create_collection(self.sm, self.shop, '5000', 'cash')
        with self.assertRaises(CollectionError):
            verify_collection(c, self.sm)
        with self.assertRaises(CollectionError):
            reject_collection(c, self.sm, 'khud')
        c.refresh_from_db()
        self.assertEqual(c.status, 'pending')

    def test_verify_refused_when_more_than_outstanding(self):
        c = create_collection(self.sm, self.shop, '20000', 'cash')
        with self.assertRaises(CollectionError):
            verify_collection(c, self.boss)
        c.refresh_from_db()
        self.assertEqual(c.status, 'pending')
        self.assertEqual(self.outstanding(), D('10000'))

    def test_totals_for_report(self):
        a = create_collection(self.sm, self.shop, '3000', 'cash')
        create_collection(self.sm, self.shop, '2000', 'cheque')
        verify_collection(a, self.boss)
        day = timezone.localdate()
        t = collection_totals([self.sm], day, day)
        self.assertEqual((t['verified'], t['pending'], t['rejected']), (D('3000'), D('2000'), D('0')))

    # ---- pages
    def test_salesman_pages_and_receipt(self):
        self.client.force_login(self.sm)
        r = self.client.get(reverse('sm_collect', args=[self.shop.pk]))
        self.assertEqual(r.status_code, 200)
        r = self.client.post(reverse('sm_collect', args=[self.shop.pk]),
                             {'amount': '5000', 'method': 'cash', 'note': 'x'})
        c = SalesmanCollection.objects.get()
        self.assertRedirects(r, reverse('sm_collection_receipt', args=[c.pk]))
        r = self.client.get(reverse('sm_collection_receipt', args=[c.pk]))
        self.assertContains(r, c.receipt_no)
        self.assertContains(r, 'Shop')
        self.assertEqual(self.client.get(reverse('sm_collections')).status_code, 200)

    def test_collect_page_404_for_shop_outside_route(self):
        self.client.force_login(self.sm)
        r = self.client.post(reverse('sm_collect', args=[self.other.pk]), {'amount': '10', 'method': 'cash'})
        self.assertEqual(r.status_code, 404)

    def test_salesman_cannot_open_another_salesmans_receipt(self):
        other_sm = User.objects.create_user('bilal', password='x')
        c = SalesmanCollection.objects.create(salesman=other_sm, customer=self.shop, amount=D('10'))
        self.client.force_login(self.sm)
        self.assertEqual(self.client.get(reverse('sm_collection_receipt', args=[c.pk])).status_code, 404)

    def test_admin_page_verify_via_http_and_salesman_blocked(self):
        c = create_collection(self.sm, self.shop, '5000', 'cash')
        self.client.force_login(self.sm)
        r = self.client.post(reverse('sm_collection_verify', args=[c.pk]))
        self.assertIn(r.status_code, (302, 403))
        c.refresh_from_db()
        self.assertEqual(c.status, 'pending')
        self.client.force_login(self.boss)
        self.assertContains(self.client.get(reverse('sm_collections_admin')), c.receipt_no)
        self.client.post(reverse('sm_collection_verify', args=[c.pk]))
        c.refresh_from_db()
        self.assertEqual(c.status, 'verified')
        self.assertEqual(self.client.get(reverse('sm_collection_admin_receipt', args=[c.pk])).status_code, 200)
