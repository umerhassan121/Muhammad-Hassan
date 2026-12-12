"""
Guest -> account tests (Step 3): guest "Account bana lein" kare to usi GST- Customer par User + CustomerProfile
ban jata hai aur purane orders khud account mein aa jate hain.

Run:  python manage.py test app.tests_suite.tests_guest_account -v 2
"""
from unittest import mock

from django.contrib.auth.models import User
from django.test import override_settings
from django.urls import reverse

from app.models import BlockedIdentity, Customer, CustomerAddress, CustomerOTP, SaleOrder
from app.tests_suite.tests_guest_order import GuestBase, NORM, OTP_SEND, OTP_VERIFY, PHONE, WA

REGISTER = 'customer_api_register'
ORDERS = 'customer_api_orders'
GUEST_ADDR = 'House 5, Street 2, Gulshan, Karachi'


def reg_body(**over):
    body = {'full_name': 'Ali Khan', 'phone': PHONE, 'email': 'ali.guest@example.com', 'city': 'Karachi',
            'address': GUEST_ADDR, 'password': 'Secret-pass-12', 'confirm_password': 'Secret-pass-12',
            'accept_privacy': True}
    body.update(over)
    return body


class GuestAccountBase(GuestBase):
    def guest_order(self):
        r = self.order()
        self.assertEqual(r.status_code, 201, r.content)
        return SaleOrder.objects.get(pk=r.json()['order']['id'])

    def otp_token(self, phone=PHONE, norm=NORM):
        with mock.patch('app.utils.whatsapp_otp.send_otp', return_value=(True, '')):
            self.assertEqual(self.post(OTP_SEND, {'phone': phone}).status_code, 200)
        code = CustomerOTP.objects.filter(phone=norm, purpose='order', is_used=False).latest('created_at').otp_code
        v = self.post(OTP_VERIFY, {'phone': phone, 'code': code})
        self.assertEqual(v.status_code, 200, v.content)
        return v.json()['otp_token']


@override_settings(**WA, GUEST_OTP_MODE='off')          # order OTP ke baghair; register par token phir bhi lazmi
class GuestRegisterApiTests(GuestAccountBase):
    def test_old_guest_orders_appear_in_account(self):
        order = self.guest_order()
        guest = order.customer
        self.assertTrue(guest.customer_code.startswith('GST-'))
        r = self.post(REGISTER, reg_body(otp_token=self.otp_token()))
        self.assertEqual(r.status_code, 201, r.content)
        j = r.json()
        self.assertTrue(j['ok'] and j['token'] and j['guest_upgraded'])
        # wohi Customer: naya nahi bana, code CUS- ho gaya
        guest.refresh_from_db()
        self.assertTrue(guest.customer_code.startswith('CUS-'))
        self.assertEqual(Customer.objects.filter(contact_number=NORM).count(), 1)
        self.assertTrue(guest.portal_profile.phone_verified)
        # purana order account ke orders mein
        o = self.get('customer_api_orders', token=j['token'])
        self.assertEqual(o.status_code, 200, o.content)
        self.assertEqual([x['id'] for x in o.json()['orders']], [order.pk])

    def test_default_address_comes_from_last_order(self):
        self.guest_order()
        self.post(REGISTER, reg_body(otp_token=self.otp_token()))
        cust = Customer.objects.get(contact_number=NORM)
        default = CustomerAddress.objects.get(customer=cust, is_default=True)
        self.assertEqual(default.address_line_1, GUEST_ADDR)
        self.assertEqual(CustomerAddress.objects.filter(customer=cust).count(), 1)   # form wala address wahi hai

    def test_different_form_address_is_kept_as_second(self):
        self.guest_order()
        self.post(REGISTER, reg_body(otp_token=self.otp_token(), address='Flat 9, Block B, Clifton, Karachi'))
        cust = Customer.objects.get(contact_number=NORM)
        self.assertEqual(CustomerAddress.objects.get(customer=cust, is_default=True).address_line_1, GUEST_ADDR)
        self.assertEqual(CustomerAddress.objects.filter(customer=cust, is_default=False).count(), 1)

    def test_refused_without_token(self):
        self.guest_order()
        r = self.post(REGISTER, reg_body())
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['code'], 'otp_required')
        self.assertTrue(Customer.objects.get(contact_number=NORM).customer_code.startswith('GST-'))
        self.assertFalse(User.objects.filter(email='ali.guest@example.com').exists())

    def test_refused_with_other_phone_token(self):
        self.guest_order()
        other = self.otp_token(phone='03007654321', norm='+923007654321')
        r = self.post(REGISTER, reg_body(otp_token=other))
        self.assertEqual(r.json()['code'], 'otp_required')
        self.assertFalse(User.objects.filter(email='ali.guest@example.com').exists())

    def test_garbage_token_refused(self):
        self.guest_order()
        r = self.post(REGISTER, reg_body(otp_token='abc.def.ghi'))
        self.assertEqual(r.json()['code'], 'otp_required')

    def test_blocked_phone_refused_even_with_token(self):
        self.guest_order()
        token = self.otp_token()
        from app.utils.blacklist import block_identity
        block_identity('phone', NORM, reason='fake')
        r = self.post(REGISTER, reg_body(otp_token=token))
        self.assertEqual((r.status_code, r.json()['code']), (403, 'blocked'))
        self.assertTrue(Customer.objects.get(contact_number=NORM).customer_code.startswith('GST-'))

    def test_registered_customer_behaviour_unchanged(self):
        # registered number: wahi 409 phone_exists, token ho ya na ho
        r = self.post(REGISTER, reg_body(phone='03001111111'))
        self.assertEqual((r.status_code, r.json()['code']), (409, 'phone_exists'))
        r = self.post(REGISTER, reg_body(phone='03001111111', otp_token='x'))
        self.assertEqual((r.status_code, r.json()['code']), (409, 'phone_exists'))

    def test_new_phone_registers_normally_without_token(self):
        r = self.post(REGISTER, reg_body(phone='03005556666'))
        self.assertEqual(r.status_code, 201, r.content)
        self.assertNotIn('guest_upgraded', r.json())

    def test_email_already_used_keeps_guest_intact(self):
        self.guest_order()
        r = self.post(REGISTER, reg_body(otp_token=self.otp_token(), email=self.a.customer.email))
        self.assertEqual(r.json()['code'], 'email_exists')
        self.assertTrue(Customer.objects.get(contact_number=NORM).customer_code.startswith('GST-'))

    def test_cannot_register_twice(self):
        self.guest_order()
        token = self.otp_token()
        self.assertEqual(self.post(REGISTER, reg_body(otp_token=token)).status_code, 201)
        r = self.post(REGISTER, reg_body(otp_token=token, email='other@example.com'))
        self.assertEqual((r.status_code, r.json()['code']), (409, 'phone_exists'))

    def test_login_works_after_upgrade_and_guest_order_now_says_registered(self):
        self.guest_order()
        self.post(REGISTER, reg_body(otp_token=self.otp_token()))
        self.assertEqual(self.post('customer_api_login', {'phone': PHONE, 'password': 'Secret-pass-12'}).status_code, 200)
        r = self.order()
        self.assertEqual(r.json()['code'], 'phone_registered')


class GuestRegisterOtpUnavailableTests(GuestAccountBase):
    def test_no_whatsapp_means_guest_cannot_self_register(self):
        self.guest_order()
        r = self.post(REGISTER, reg_body())
        self.assertEqual((r.status_code, r.json()['code']), (503, 'otp_unavailable'))
        self.assertTrue(Customer.objects.get(contact_number=NORM).customer_code.startswith('GST-'))


@override_settings(**WA, GUEST_OTP_MODE='off')
class GuestRegisterWebTests(GuestAccountBase):
    URL = 'customer_register'

    def web_body(self, **over):
        b = reg_body(**over)
        b.pop('accept_privacy', None)
        return b

    def test_web_refused_without_token(self):
        self.guest_order()
        r = self.client.post(reverse(self.URL), self.web_body())
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Customer.objects.get(contact_number=NORM).customer_code.startswith('GST-'))
        self.assertFalse(User.objects.filter(email='ali.guest@example.com').exists())

    def test_web_upgrade_with_token_keeps_orders(self):
        order = self.guest_order()
        r = self.client.post(reverse(self.URL), self.web_body(otp_token=self.otp_token()))
        self.assertEqual(r.status_code, 302)
        cust = Customer.objects.get(contact_number=NORM)
        self.assertTrue(cust.customer_code.startswith('CUS-'))
        self.assertTrue(SaleOrder.objects.filter(pk=order.pk, customer=cust).exists())
        self.assertTrue(hasattr(cust, 'portal_profile'))

    def test_web_registered_phone_unchanged(self):
        r = self.client.post(reverse(self.URL), self.web_body(phone='03001111111'))
        self.assertEqual(r.status_code, 302)
        self.assertIn('login', r['Location'])

    def test_web_blocked_phone_refused(self):
        self.guest_order()
        token = self.otp_token()
        from app.utils.blacklist import block_identity
        block_identity('phone', NORM, reason='fake')
        self.client.post(reverse(self.URL), self.web_body(otp_token=token))
        self.assertTrue(Customer.objects.get(contact_number=NORM).customer_code.startswith('GST-'))
