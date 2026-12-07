"""
Wholesale Step 6: apni gari se delivery (Vehicle, partial challan, dispatch notification, customer ko dikhna).

Run:  python manage.py test app.tests_suite.tests_challan_delivery

NOTE: Django project is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye. Agar setUp ki kisi
line par field ka naam alag nikle (jaise CustomerProfile / Notification ki zaroori fields) to wahan theek kar lein.
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from app.models import (Customer, CustomerProfile, DeliveryChallan, Inventory, Notification, Product,
                        SaleOrder, SaleOrderItem, StockBatch, Vehicle, Warehouse)
from app.utils.challan_dispatch import (ChallanError, create_challan, dispatch_challan, pending_rows,
                                        receive_challan)

D = Decimal


class ChallanDeliveryTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 200, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 200, self.wh)
        self.cust = Customer.objects.create(name='Small Shop', customer_code='W-001', customer_type='wholesale')
        self.cust_user = User.objects.create_user('shop1', password='x')
        CustomerProfile.objects.create(customer=self.cust, user=self.cust_user)
        self.other_user = User.objects.create_user('shop2', password='x')
        CustomerProfile.objects.create(
            customer=Customer.objects.create(name='Other', customer_code='W-002', customer_type='wholesale'),
            user=self.other_user)
        self.van_a = Vehicle.objects.create(name='Suzuki A', vehicle_no='lhr 1234',
                                            driver_name='Ali', driver_phone='0300111')
        self.van_b = Vehicle.objects.create(name='Hilux B', vehicle_no='LHR-5678',
                                            driver_name='Bilal', driver_phone='0300222')
        self.order = SaleOrder.objects.create(customer=self.cust, warehouse=self.wh, status='confirmed',
                                              order_source='wholesale_portal')
        SaleOrderItem.objects.create(order=self.order, product=self.p, qty=100, price=D('85'))

    # ---- Vehicle
    def test_vehicle_no_is_normalised_and_unique(self):
        self.assertEqual(self.van_a.vehicle_no, 'LHR 1234')
        with self.assertRaises(Exception):
            Vehicle.objects.create(name='Dup', vehicle_no='lhr  1234')

    def test_challan_fills_vehicle_and_driver(self):
        challan = create_challan(self.order, self.staff, {self.p.pk: 60}, vehicle=self.van_a)
        self.assertEqual(challan.vehicle_no, 'LHR 1234')
        self.assertEqual(challan.driver_name, 'Ali')
        self.assertEqual(challan.driver_contact, '0300111')

    # ---- partial delivery
    def test_two_challans_two_vehicles_pending_goes_down(self):
        c1 = create_challan(self.order, self.staff, {self.p.pk: 60}, vehicle=self.van_a)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'partially_delivered')
        self.assertEqual(pending_rows(self.order)[0]['pending'], 40)
        c2 = create_challan(self.order, self.staff, {self.p.pk: 40}, vehicle=self.van_b)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'delivered')
        self.assertEqual(pending_rows(self.order), [])
        self.assertEqual(c1.vehicle, self.van_a)
        self.assertEqual(c2.vehicle, self.van_b)
        self.assertEqual(c1.items.get().pending_qty, 40)
        self.assertEqual(c2.items.get().pending_qty, 0)

    def test_cannot_send_more_than_pending(self):
        create_challan(self.order, self.staff, {self.p.pk: 60}, vehicle=self.van_a)
        with self.assertRaises(ChallanError):
            create_challan(self.order, self.staff, {self.p.pk: 50}, vehicle=self.van_b)
        self.assertEqual(DeliveryChallan.objects.count(), 1)

    def test_default_is_all_pending(self):
        create_challan(self.order, self.staff, {self.p.pk: 30})
        challan = create_challan(self.order, self.staff)
        self.assertEqual(challan.items.get().qty, 70)

    def test_nothing_pending_or_wrong_status(self):
        create_challan(self.order, self.staff)
        with self.assertRaises(ChallanError):
            create_challan(self.order, self.staff)
        pending = SaleOrder.objects.create(customer=self.cust, warehouse=self.wh, status='pending')
        SaleOrderItem.objects.create(order=pending, product=self.p, qty=5, price=D('85'))
        with self.assertRaises(ChallanError):
            create_challan(pending, self.staff)

    # ---- dispatch
    def test_dispatch_notifies_customer_with_vehicle_and_driver_phone(self):
        challan = create_challan(self.order, self.staff, {self.p.pk: 60}, vehicle=self.van_a)
        self.assertIsNone(challan.dispatched_at)
        dispatch_challan(challan, self.staff)
        challan.refresh_from_db()
        self.assertIsNotNone(challan.dispatched_at)
        note = Notification.objects.filter(user=self.cust_user).latest('id')
        self.assertIn('LHR 1234', note.message)
        self.assertIn('0300111', note.message)
        self.assertIn('Urea x 60', note.message)

    def test_dispatch_only_once_and_needs_vehicle(self):
        no_van = create_challan(self.order, self.staff, {self.p.pk: 10})
        with self.assertRaises(ChallanError):
            dispatch_challan(no_van, self.staff)
        challan = create_challan(self.order, self.staff, {self.p.pk: 20}, vehicle=self.van_a)
        dispatch_challan(challan, self.staff)
        with self.assertRaises(ChallanError):
            dispatch_challan(challan, self.staff)
        self.assertEqual(Notification.objects.filter(user=self.cust_user).count(), 1)

    def test_receive_needs_dispatch_first(self):
        challan = create_challan(self.order, self.staff, {self.p.pk: 10}, vehicle=self.van_a)
        with self.assertRaises(ChallanError):
            receive_challan(challan, self.staff)
        dispatch_challan(challan, self.staff)
        receive_challan(challan, self.staff)
        challan.refresh_from_db()
        self.assertIsNotNone(challan.received_at)

    # ---- views
    def test_order_page_form_creates_challan(self):
        self.client.force_login(self.staff)
        url = reverse('sale_order_create_challan', args=[self.order.pk])
        r = self.client.post(url, {'vehicle': self.van_a.pk, f'qty_{self.p.pk}': '60', 'dispatch_now': '1'})
        self.assertEqual(r.status_code, 302)
        challan = DeliveryChallan.objects.get()
        self.assertEqual(challan.items.get().qty, 60)
        self.assertIsNotNone(challan.dispatched_at)

    def test_order_page_form_blocks_more_than_pending(self):
        self.client.force_login(self.staff)
        url = reverse('sale_order_create_challan', args=[self.order.pk])
        self.client.post(url, {f'qty_{self.p.pk}': '60'})
        self.client.post(url, {f'qty_{self.p.pk}': '50'})             # baqi sirf 40
        self.assertEqual(DeliveryChallan.objects.count(), 1)

    def test_get_does_not_create_challan(self):
        self.client.force_login(self.staff)
        self.client.get(reverse('sale_order_create_challan', args=[self.order.pk]))
        self.assertEqual(DeliveryChallan.objects.count(), 0)

    def test_order_detail_page_shows_form(self):
        self.client.force_login(self.staff)
        r = self.client.get(reverse('sale_order_detail', args=[self.order.pk]))
        self.assertContains(r, f'name="qty_{self.p.pk}"')
        self.assertContains(r, 'LHR 1234')

    def test_print_page(self):
        challan = create_challan(self.order, self.staff, {self.p.pk: 60}, vehicle=self.van_a)
        self.client.force_login(self.staff)
        r = self.client.get(reverse('challan_print', args=[challan.pk]))
        self.assertContains(r, 'DELIVERY CHALLAN')
        self.assertContains(r, 'LHR 1234')
        self.assertContains(r, 'Receiver')

    # ---- customer ka page
    def test_customer_sees_only_dispatched_challans_with_vehicle_and_driver(self):
        dispatched = create_challan(self.order, self.staff, {self.p.pk: 60}, vehicle=self.van_a)
        dispatch_challan(dispatched, self.staff)
        create_challan(self.order, self.staff, {self.p.pk: 40}, vehicle=self.van_b)     # abhi dispatch nahi
        self.client.force_login(self.cust_user)
        r = self.client.get(reverse('wh_order_detail', args=[self.order.pk]))
        self.assertContains(r, 'LHR 1234')
        self.assertContains(r, '0300111')
        self.assertNotContains(r, 'LHR-5678')
        self.assertNotContains(r, '0300222')

    def test_other_customer_cannot_open_order(self):
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(reverse('wh_order_detail', args=[self.order.pk])).status_code, 404)
