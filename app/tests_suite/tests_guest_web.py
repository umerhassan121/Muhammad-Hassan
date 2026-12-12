"""
Website par bina login checkout (Step 4): GET /shop/checkout/ guest form, POST /shop/place-guest-order/,
aur ye ke API aur web dono ek hi create_guest_order se chalte hain.

Run:  python manage.py test app.tests_suite.tests_guest_web -v 2
"""
from unittest import mock

from django.test import override_settings
from django.urls import reverse

from app.customer import views_guest_order as guest
from app.models import Customer, SaleOrder
from app.tests_suite.tests_guest_order import GuestBase, NORM, OTP_SEND, OTP_VERIFY, PHONE, WA

CHECKOUT = 'checkout'
PLACE = 'place_guest_order'
ADDRESS = 'House 5, Street 2, Gulshan, Karachi'


class WebGuestBase(GuestBase):
    def fill_session_cart(self, qty=2):
        s = self.client.session
        s['cart'] = {str(self.p.pk): {'product_id': self.p.pk, 'name': self.p.name, 'price': 100,
                                      'quantity': qty, 'option_ids': [], 'options_extra': 0}}
        s.save()

    def web_place(self, key='webkey-12345678', **over):
        body = {'name': 'Ali Khan', 'phone': PHONE, 'address': ADDRESS, 'delivery_type': 'standard',
                'idempotency_key': key}
        body.update(over)
        return self.client.post(reverse(PLACE), body)


class GuestCheckoutPageTests(WebGuestBase):
    def test_guest_sees_form_not_login_redirect(self):
        self.fill_session_cart()
        r = self.client.get(reverse(CHECKOUT))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Order without an account')
        self.assertContains(r, reverse(PLACE))

    def test_empty_cart_goes_to_shop(self):
        r = self.client.get(reverse(CHECKOUT))
        self.assertEqual(r.status_code, 302)

    @override_settings(GUEST_ORDER_ENABLED=False)
    def test_guest_disabled_still_redirects_to_login(self):
        self.fill_session_cart()
        r = self.client.get(reverse(CHECKOUT))
        self.assertEqual(r.status_code, 302)
        self.assertIn('login', r['Location'])

    def test_logged_in_customer_keeps_old_checkout(self):
        self.fill_session_cart()
        self.client.force_login(self.a.user)
        r = self.client.get(reverse(CHECKOUT))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'Order without an account')


class GuestWebOrderTests(WebGuestBase):
    def test_web_order_without_login(self):
        self.fill_session_cart()
        r = self.web_place()
        self.assertEqual(r.status_code, 200, r.content)
        self.assertContains(r, 'Order received')
        self.assertContains(r, '/shop/track/g/')
        self.assertContains(r, reverse('customer_register'))
        order = SaleOrder.objects.get()
        self.assertTrue(order.customer.customer_code.startswith('GST-'))
        self.assertEqual(order.payment_method, 'cod')
        self.assertEqual(order.delivery_address, ADDRESS)
        # cart saaf
        self.assertEqual(self.client.session.get('cart'), {})

    def test_success_page_shows_install_card_only_when_apk_exists(self):
        """Install app card tab hi aaye jab server par shop.apk ho (SHOP_APK_URL)."""
        self.fill_session_cart()
        with mock.patch('app.config.context_processors._shop_apk_url', return_value='/shop/app/download/'):
            r = self.web_place()
        self.assertContains(r, 'guestInstallApp')
        self.assertContains(r, '/shop/app/download/')

    def test_success_page_hides_install_card_without_apk(self):
        self.fill_session_cart()
        with mock.patch('app.config.context_processors._shop_apk_url', return_value=''):
            r = self.web_place()
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'guestInstallApp')

    def test_external_apk_url_used_when_no_local_file(self):
        """Server par shop.apk na ho to https wala bahar ka link (GitHub Release) chalna chahiye."""
        from app.config import context_processors as cp
        url = 'https://github.com/o/r/releases/download/customer-latest/shop.apk'
        with mock.patch('app.customer.views_info_pages.shop_apk_path', return_value=None), \
                override_settings(SHOP_APK_EXTERNAL_URL=url):
            self.assertEqual(cp._shop_apk_url(), url)

    def test_external_apk_url_must_be_https(self):
        from app.config import context_processors as cp
        with mock.patch('app.customer.views_info_pages.shop_apk_path', return_value=None), \
                override_settings(SHOP_APK_EXTERNAL_URL='http://example.com/shop.apk'):
            self.assertEqual(cp._shop_apk_url(), '')

    def test_local_apk_wins_over_external(self):
        from app.config import context_processors as cp
        with mock.patch('app.customer.views_info_pages.shop_apk_path', return_value='/x/shop.apk'), \
                override_settings(SHOP_APK_EXTERNAL_URL='https://example.com/shop.apk'):
            self.assertEqual(cp._shop_apk_url(), reverse('shop_app_download'))

    def test_map_pin_is_saved(self):
        self.fill_session_cart()
        self.web_place(lat='24.8607', lng='67.0011')
        order = SaleOrder.objects.get()
        self.assertEqual(float(order.delivery_lat), 24.8607)

    def test_requires_post_and_csrf(self):
        self.assertEqual(self.client.get(reverse(PLACE)).status_code, 405)
        from django.test import Client
        strict = Client(enforce_csrf_checks=True)
        s = strict.session
        s['cart'] = {str(self.p.pk): {'product_id': self.p.pk, 'name': 'x', 'price': 100, 'quantity': 1}}
        s.save()
        self.assertEqual(strict.post(reverse(PLACE), {'name': 'Ali Khan'}).status_code, 403)

    def test_error_shows_form_again_with_values(self):
        self.fill_session_cart()
        r = self.web_place(address='short')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Enter your full delivery address')
        self.assertContains(r, 'Ali Khan')            # form ka data wapas
        self.assertEqual(SaleOrder.objects.count(), 0)
        self.assertTrue(self.client.session.get('cart'))      # cart salamat

    def test_registered_phone_is_told_to_login(self):
        self.fill_session_cart()
        r = self.web_place(phone='03001111111')
        self.assertContains(r, 'already has an account')
        self.assertEqual(SaleOrder.objects.count(), 0)

    def test_double_post_same_key_makes_one_order(self):
        self.fill_session_cart()
        self.web_place()
        self.fill_session_cart()
        self.web_place()                                # wahi key: duplicate, naya order nahi
        self.assertEqual(SaleOrder.objects.count(), 1)

    def test_empty_cart_post_redirects(self):
        r = self.web_place()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(SaleOrder.objects.count(), 0)

    @override_settings(GUEST_ORDER_ENABLED=False)
    def test_disabled_switch_stops_web_orders(self):
        self.fill_session_cart()
        r = self.web_place()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(SaleOrder.objects.count(), 0)


@override_settings(**WA, GUEST_OTP_MODE='first')
class GuestWebOtpTests(WebGuestBase):
    def test_otp_required_reopens_box(self):
        self.fill_session_cart()
        r = self.web_place()
        self.assertEqual(SaleOrder.objects.count(), 0)
        self.assertContains(r, 'otp_box')
        self.assertContains(r, 'verify your phone number')

    def test_order_with_verified_token(self):
        from app.models import CustomerOTP
        with mock.patch('app.utils.whatsapp_otp.send_otp', return_value=(True, '')):
            self.assertEqual(self.post(OTP_SEND, {'phone': PHONE}).status_code, 200)
        code = CustomerOTP.objects.filter(phone=NORM, purpose='order', is_used=False).latest('created_at').otp_code
        token = self.post(OTP_VERIFY, {'phone': PHONE, 'code': code}).json()['otp_token']
        self.fill_session_cart()
        r = self.web_place(otp_token=token)
        self.assertContains(r, 'Order received')
        self.assertEqual(SaleOrder.objects.count(), 1)


class SharedCoreTests(WebGuestBase):
    def test_create_guest_order_returns_tuple(self):
        from django.test import RequestFactory
        req = RequestFactory().post('/x')
        ok, payload, status = guest.create_guest_order(
            req, 'Ali Khan', PHONE, ADDRESS, [{'product_id': self.p.pk, 'quantity': 1}],
            idempotency_key='core-key-12345')
        self.assertTrue(ok)
        self.assertEqual(status, 201)
        self.assertIn('/shop/track/g/', payload['tracking_url'])
        ok, payload, status = guest.create_guest_order(req, 'Al', PHONE, ADDRESS, [], idempotency_key='k')
        self.assertFalse(ok)
        self.assertEqual((status, payload['code']), (400, 'name'))

    def test_api_and_web_use_same_core(self):
        with mock.patch.object(guest, 'create_guest_order', wraps=guest.create_guest_order) as m:
            self.assertEqual(self.order().status_code, 201)       # API
            self.fill_session_cart()
            self.web_place(key='webkey-87654321', phone='03007654321')
        self.assertEqual(m.call_count, 2)
