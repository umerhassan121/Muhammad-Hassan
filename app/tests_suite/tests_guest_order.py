"""
Guest checkout tests: api/customer/guest/order/, guest/track/<token>/, shop/track/g/<token>/.

Run:  python manage.py test app.tests_suite.tests_guest_order -v 2
"""
from datetime import timedelta
from decimal import Decimal

from django.test import override_settings
from django.urls import reverse
from django.utils.timezone import now

from app.models import Customer, CustomerOrderKey, SaleOrder
from app.tests_suite.tests_customer_checkout import CheckoutBase

D = Decimal
GUEST = 'customer_api_guest_order'
TRACK = 'customer_api_guest_track'


class GuestBase(CheckoutBase):
    def order(self, key=None, items=None, **extra):
        body = {
            'name': 'Ali Khan', 'phone': '03451234567', 'address': 'House 5, Street 2, Gulshan, Karachi',
            'idempotency_key': key or self.key(),
            'items': items if items is not None else [{'product_id': self.p.pk, 'quantity': 2}],
        }
        body.update(extra)
        return self.post(GUEST, body)          # token nahi: guest

    def track(self, token):
        return self.client.get(reverse(TRACK, args=[token]))


class GuestOrderTests(GuestBase):
    def test_guest_places_order_without_login(self):
        r = self.order()
        self.assertEqual(r.status_code, 201, r.content)
        j = r.json()
        self.assertTrue(j['ok'])
        self.assertIn('/shop/track/g/', j['tracking_url'])
        order = SaleOrder.objects.get(pk=j['order']['id'])
        self.assertIn('GUEST ORDER', order.notes)
        self.assertEqual(order.payment_method, 'cod')
        self.assertIsNone(order.created_by)
        self.assertTrue(order.customer.customer_code.startswith('GST-'))
        self.assertEqual(order.delivery_address, 'House 5, Street 2, Gulshan, Karachi')

    def test_same_key_returns_same_order(self):
        k = self.key()
        a = self.order(key=k).json()
        b = self.order(key=k).json()
        self.assertTrue(b['duplicate'])
        self.assertEqual(a['order']['id'], b['order']['id'])
        self.assertEqual(SaleOrder.objects.count(), 1)

    def test_same_phone_reuses_guest_customer(self):
        self.assertEqual(self.order().status_code, 201)
        SaleOrder.objects.update(created_at=now() - timedelta(minutes=5))     # 30 second wali hifazat se bahar
        self.assertEqual(self.order().status_code, 201)
        self.assertEqual(Customer.objects.filter(customer_code__startswith='GST-').count(), 1)
        self.assertEqual(SaleOrder.objects.count(), 2)

    def test_registered_phone_cannot_order_as_guest(self):
        r = self.order(phone='03001111111')            # self.ta ka registered number
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['code'], 'phone_registered')
        self.assertEqual(SaleOrder.objects.count(), 0)

    def test_validation(self):
        self.assertEqual(self.order(phone='123').json()['code'], 'phone')
        self.assertEqual(self.order(name='Al').json()['code'], 'name')
        self.assertEqual(self.order(address='short').json()['code'], 'address')
        self.assertEqual(self.order(items=[]).json()['code'], 'bad_items')
        self.assertEqual(self.order(items=[{'product_id': self.p.pk, 'quantity': 0}]).json()['code'], 'bad_items')
        self.assertEqual(self.order(key='x').json()['code'], 'bad_key')
        self.assertEqual(SaleOrder.objects.count(), 0)

    def test_out_of_stock_blocked(self):
        r = self.order(items=[{'product_id': self.p.pk, 'quantity': 999}])
        self.assertGreaterEqual(r.status_code, 409)
        self.assertEqual(SaleOrder.objects.count(), 0)

    def test_wrong_method(self):
        self.assertEqual(self.client.get(reverse(GUEST)).status_code, 405)

    @override_settings(GUEST_ORDER_PHONE_LIMIT=1)
    def test_phone_rate_limit(self):
        self.assertEqual(self.order().status_code, 201)
        self.assertEqual(self.order().status_code, 429)

    @override_settings(GUEST_ORDER_MAX_TOTAL=10)
    def test_guest_limit(self):
        r = self.order()
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['code'], 'guest_limit')

    @override_settings(GUEST_ORDER_ENABLED=False)
    def test_can_be_switched_off(self):
        self.assertEqual(self.order().json()['code'], 'guest_disabled')


class GuestTrackTests(GuestBase):
    def test_track_hides_phone_and_address(self):
        token = self.order().json()['track_token']
        r = self.track(token)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Cache-Control'], 'no-store')
        body = r.content.decode()
        self.assertNotIn('03451234567', body)
        self.assertNotIn('+923451234567', body)
        self.assertNotIn('Gulshan', body)
        j = r.json()
        self.assertEqual(j['stage'], 'placed')
        self.assertEqual(j['status'], 'pending')

    def test_bad_token_is_404(self):
        self.assertEqual(self.track('not-a-real-token').status_code, 404)

    def test_tampered_token_is_404(self):
        token = self.order().json()['track_token']
        self.assertEqual(self.track(token[:-2] + 'xx').status_code, 404)

    def test_page_renders(self):
        token = self.order().json()['track_token']
        r = self.client.get(reverse('guest_track_page', args=[token]))
        self.assertEqual(r.status_code, 200)
        self.assertIn(b'Track your order', r.content)


# ---------------------------------------------------------------- OTP

from unittest import mock

from app.models import CustomerOTP

OTP_SEND = 'customer_api_guest_otp_send'
OTP_VERIFY = 'customer_api_guest_otp_verify'
WA = dict(WHATSAPP_PHONE_NUMBER_ID='123', WHATSAPP_ACCESS_TOKEN='tok', WHATSAPP_OTP_TEMPLATE='otp_tpl')
PHONE = '03451234567'
NORM = '+923451234567'


@override_settings(**WA)
class GuestOtpTests(GuestBase):
    def send_otp(self, phone=PHONE, ok=True):
        with mock.patch('app.utils.whatsapp_otp.send_otp', return_value=(ok, '' if ok else 'boom')) as m:
            r = self.post(OTP_SEND, {'phone': phone})
        return r, m

    def code(self):
        return CustomerOTP.objects.filter(phone=NORM, purpose='order', is_used=False).latest('created_at').otp_code

    def verify(self, code=None, phone=PHONE):
        return self.post(OTP_VERIFY, {'phone': phone, 'code': code or self.code()})

    def test_order_needs_otp_first(self):
        r = self.order()
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['code'], 'otp_required')
        self.assertEqual(SaleOrder.objects.count(), 0)

    def test_full_flow_then_phone_is_trusted(self):
        r, m = self.send_otp()
        self.assertEqual(r.status_code, 200, r.content)
        m.assert_called_once()
        v = self.verify()
        self.assertEqual(v.status_code, 200, v.content)
        token = v.json()['otp_token']
        self.assertEqual(self.order(otp_token=token).status_code, 201)
        # verified number: agle order par OTP nahi
        SaleOrder.objects.update(created_at=now() - timedelta(minutes=5))
        self.assertEqual(self.order().status_code, 201)

    def test_wrong_code(self):
        self.send_otp()
        r = self.verify(code='000000' if self.code() != '000000' else '111111')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'bad_code')

    def test_token_is_bound_to_phone(self):
        self.send_otp()
        token = self.verify().json()['otp_token']
        r = self.order(phone='03459999999', otp_token=token)
        self.assertEqual(r.json()['code'], 'otp_required')

    def test_bad_token_rejected(self):
        self.assertEqual(self.order(otp_token='junk').json()['code'], 'otp_required')

    def test_send_failure_is_reported(self):
        r, _ = self.send_otp(ok=False)
        self.assertEqual(r.status_code, 502)
        self.assertEqual(r.json()['code'], 'otp_send_failed')

    def test_resend_cooldown(self):
        self.assertEqual(self.send_otp()[0].status_code, 200)
        r, _ = self.send_otp()
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()['code'], 'wait')

    def test_registered_phone_gets_no_otp(self):
        r, m = self.send_otp(phone='03001111111')       # self.ta ka registered number
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['code'], 'phone_registered')
        m.assert_not_called()
        self.assertEqual(self.order(phone='03001111111').json()['code'], 'phone_registered')

    @override_settings(GUEST_OTP_MODE='always')
    def test_always_mode_ignores_trust(self):
        self.send_otp()
        token = self.verify().json()['otp_token']
        self.assertEqual(self.order(otp_token=token).status_code, 201)
        SaleOrder.objects.update(created_at=now() - timedelta(minutes=5))
        self.assertEqual(self.order().json()['code'], 'otp_required')

    @override_settings(GUEST_OTP_MODE='off')
    def test_off_mode(self):
        self.assertEqual(self.order().status_code, 201)

    @override_settings(GUEST_OTP_ABOVE=10)
    def test_big_order_needs_otp_even_if_trusted(self):
        self.send_otp()
        token = self.verify().json()['otp_token']
        self.assertEqual(self.order(otp_token=token).status_code, 201)
        SaleOrder.objects.update(created_at=now() - timedelta(minutes=5))
        self.assertEqual(self.order().json()['code'], 'otp_required')       # trusted, magar raqam hadd se zyada


class GuestOtpNotConfiguredTests(GuestBase):
    def test_orders_still_work_without_whatsapp(self):
        self.assertEqual(self.order().status_code, 201)

    def test_send_says_unavailable(self):
        r = self.post(OTP_SEND, {'phone': PHONE})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()['code'], 'otp_unavailable')


# ---------------------------------------------------------------- admin controls / block / confirm call

from django.contrib.auth.models import User

from app.models import BlockedIdentity


class GuestAdminTests(GuestBase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser('boss', 'boss@example.com', 'pass12345')

    def make_order(self, **kw):
        r = self.order(**kw)
        self.assertEqual(r.status_code, 201, r.content)
        return SaleOrder.objects.get(pk=r.json()['order']['id'])

    # ---- block
    def test_block_phone_stops_guest_orders_and_otp(self):
        order = self.make_order()
        self.client.force_login(self.admin)
        r = self.client.post(reverse('guest_order_block_phone', args=[order.pk]), {'reason': 'fake order'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(BlockedIdentity.objects.filter(kind='phone', is_active=True, source='guest').exists())
        self.client.logout()
        SaleOrder.objects.update(created_at=now() - timedelta(minutes=5))
        r = self.order()
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['code'], 'blocked')
        self.assertEqual(self.post(OTP_SEND, {'phone': PHONE}).json()['code'], 'blocked')
        self.assertEqual(self.post(OTP_VERIFY, {'phone': PHONE, 'code': '123456'}).json()['code'], 'blocked')
        self.assertEqual(SaleOrder.objects.count(), 1)

    def test_cannot_block_registered_customer_from_here(self):
        order = self.make_order()
        order.customer.customer_code = 'CUS-00001'        # ab ye guest nahi
        order.customer.save(update_fields=['customer_code'])
        self.client.force_login(self.admin)
        self.client.post(reverse('guest_order_block_phone', args=[order.pk]))
        self.assertFalse(BlockedIdentity.objects.filter(source='guest').exists())

    def test_admin_actions_need_login_and_post(self):
        order = self.make_order()
        for name in ('guest_order_block_phone', 'guest_order_confirm_call'):
            url = reverse(name, args=[order.pk])
            self.assertEqual(self.client.post(url).status_code, 302)            # login par bhej do
            self.assertFalse(BlockedIdentity.objects.exists())
            self.client.force_login(self.admin)
            self.assertEqual(self.client.get(url).status_code, 405)
            self.client.logout()

    # ---- confirmation call
    @override_settings(GUEST_CONFIRM_ABOVE=10)
    def test_big_guest_order_is_flagged_and_can_be_confirmed(self):
        r = self.order()
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json()['confirmation_call'])
        order = SaleOrder.objects.get(pk=r.json()['order']['id'])
        self.assertIn('CONFIRM BY CALL', order.notes)
        self.assertTrue(order.awaiting_call)                     # Step 6: asal hold
        self.client.force_login(self.admin)
        self.client.post(reverse('guest_order_confirm_call', args=[order.pk]))
        order.refresh_from_db()
        self.assertFalse(order.awaiting_call)
        self.assertIn('CALL CONFIRMED', order.notes)
        self.assertIn('boss', order.notes)

    def test_small_guest_order_not_flagged(self):
        r = self.order()
        self.assertFalse(r.json()['confirmation_call'])
        self.assertNotIn('CONFIRM BY CALL', SaleOrder.objects.get(pk=r.json()['order']['id']).notes)

    # ---- screens
    @override_settings(GUEST_CONFIRM_ABOVE=10)
    def test_list_and_detail_show_guest_badge(self):
        order = self.make_order()
        self.client.force_login(self.admin)
        lst = self.client.get(reverse('sale_order_list'))
        self.assertEqual(lst.status_code, 200)
        self.assertContains(lst, 'GUEST')
        self.assertContains(self.client.get(reverse('sale_order_list') + '?guest=call'), order.order_no)
        det = self.client.get(reverse('sale_order_detail', args=[order.pk]))
        self.assertEqual(det.status_code, 200)
        self.assertContains(det, 'Block this number')
        self.assertContains(det, 'Call confirmed')

    def test_normal_order_has_no_guest_box(self):
        from app.models import Warehouse
        self.client.force_login(self.admin)
        cust = Customer.objects.create(name='Walk In', customer_code='CUS-77777', contact_number='+923009998888')
        wh = Warehouse.objects.get_or_create(name='Main')[0]
        order = SaleOrder.objects.create(customer=cust, warehouse=wh, status='pending', order_no='ZZ-1')
        det = self.client.get(reverse('sale_order_detail', args=[order.pk]))
        self.assertEqual(det.status_code, 200)
        self.assertNotContains(det, 'Block this number')
