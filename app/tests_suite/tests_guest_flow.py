"""
Guest Step 7: guest order (Customer.customer_code "GST-...", profile / user nahi) vendor, rider, wallet aur tracking mein
kahin tootay na. Run:  python manage.py test app.tests_suite.tests_guest_flow -v 2
"""
from decimal import Decimal
from unittest import mock

from app.customer import offers, store_orders
from app.customer.views_guest_order import _track_payload
from app.customer.views_rider_api import _order_json as rider_order_json
from app.customer.views_vendor_api.orders import _order_json as vendor_order_json
from app.models import DeliveryInfo, LoyaltyTransaction, SaleOrder, WalletTransaction
from app.tests_suite.tests_guest_order import GuestBase

ADDR = 'House 5, Street 2, Gulshan, Karachi'


class GuestFlowBase(GuestBase):
    def make_order(self, **extra):
        r = self.order(**extra)
        self.assertEqual(r.status_code, 201, r.content)
        return SaleOrder.objects.get(pk=r.json()['order']['id'])


class GuestPeopleScreensTests(GuestFlowBase):
    def test_guest_has_no_profile(self):
        order = self.make_order()
        self.assertIsNone(getattr(order.customer, 'portal_profile', None))
        self.assertIsNone(store_orders._customer_user(order))

    def test_rider_json_uses_order_address_and_pin(self):
        order = self.make_order(lat=31.5204, lng=74.3587)
        j = rider_order_json(SaleOrder.objects.select_related('customer').get(pk=order.pk))
        self.assertEqual(j['customer']['address'], ADDR)
        self.assertAlmostEqual(j['customer']['lat'], 31.5204, places=3)
        self.assertAlmostEqual(j['customer']['lng'], 74.3587, places=3)
        self.assertEqual(j['customer']['phone'], '+923451234567')

    def test_rider_json_without_pin_does_not_crash(self):
        order = self.make_order()
        j = rider_order_json(SaleOrder.objects.select_related('customer').get(pk=order.pk))
        self.assertIsNone(j['customer']['lat'])
        self.assertEqual(j['customer']['address'], ADDR)

    def test_vendor_json_shows_this_orders_address_not_latest_customer_address(self):
        first = self.make_order()
        SaleOrder.objects.update(created_at=first.created_at.replace(year=first.created_at.year - 1))
        self.make_order(address='Flat 9, Block C, Model Town, Lahore')       # customer.address ab naya
        old = SaleOrder.objects.select_related('customer').prefetch_related('items__product').get(pk=first.pk)
        self.assertEqual(vendor_order_json(old)['customer']['address'], ADDR)


class GuestLifecycleTests(GuestFlowBase):
    def test_accept_ready_delivered_do_not_crash_for_guest(self):
        order = self.make_order()
        for action in ('accept', 'ready', 'delivered'):
            order = SaleOrder.objects.get(pk=order.pk)
            store_orders.apply_vendor_action(order, action, user=None)
        order.refresh_from_db()
        self.assertIn(order.status, ('delivered', 'invoiced'))

    def test_guest_gets_no_cashback_or_points(self):
        order = self.make_order()
        SaleOrder.objects.filter(pk=order.pk).update(status='delivered')
        order.refresh_from_db()
        with mock.patch.object(offers, 'cashback_for', return_value=Decimal('10')), \
                mock.patch.object(offers, 'points_for', return_value=5):
            offers.sync_status(order)
        self.assertFalse(WalletTransaction.objects.filter(order=order).exists())
        self.assertFalse(LoyaltyTransaction.objects.filter(order=order).exists())

    def test_registered_customer_still_gets_cashback(self):
        order = self.make_order()
        order.customer.customer_code = 'CUS-00009'
        order.customer.save(update_fields=['customer_code'])
        SaleOrder.objects.filter(pk=order.pk).update(status='delivered')
        order = SaleOrder.objects.select_related('customer').get(pk=order.pk)
        with mock.patch.object(offers, 'cashback_for', return_value=Decimal('10')), \
                mock.patch.object(offers, 'points_for', return_value=0):
            offers.sync_status(order)
        self.assertTrue(WalletTransaction.objects.filter(order=order, kind='cashback').exists())


class GuestDeliveryCodeTests(GuestFlowBase):
    def setUp(self):
        super().setUp()
        self.order_obj = self.make_order()
        SaleOrder.objects.filter(pk=self.order_obj.pk).update(status='ready')
        self.order_obj = SaleOrder.objects.get(pk=self.order_obj.pk)
        DeliveryInfo.objects.create(sale_order=self.order_obj, status='assigned', rider_name='Bilal',
                                    rider_contact='03001112223')

    def test_code_shown_when_switch_on(self):
        from app.customer import delivery_otp
        with mock.patch('app.module_config.shop_flags.shop_flag', return_value=True):
            p = _track_payload(self.order_obj)
        self.assertEqual(p['delivery_code'], delivery_otp.code_for(self.order_obj))

    def test_code_hidden_when_switch_off(self):
        with mock.patch('app.module_config.shop_flags.shop_flag', return_value=False):
            self.assertEqual(_track_payload(self.order_obj)['delivery_code'], '')

    def test_code_hidden_after_delivery(self):
        DeliveryInfo.objects.filter(sale_order=self.order_obj).update(status='delivered')
        SaleOrder.objects.filter(pk=self.order_obj.pk).update(status='delivered')
        order = SaleOrder.objects.get(pk=self.order_obj.pk)
        with mock.patch('app.module_config.shop_flags.shop_flag', return_value=True):
            self.assertEqual(_track_payload(order)['delivery_code'], '')
