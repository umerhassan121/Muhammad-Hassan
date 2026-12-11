"""Vendor app: create a customer account for a customer (name + phone, one-time temporary password).

Run:  python manage.py test app.tests_suite.tests_vendor_customer_create
"""
import json
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from app.customer.views_customer_auth import normalize_phone
from app.customer.views_vendor_api.core import _make_staff_token
from app.models import Customer, CustomerAddress, CustomerProfile, VendorStaff
from app.tests_suite.tests_vendor_api import PASSWORD, VendorApiBase

NEW_PHONE = '03123456789'


class CustomerCreateTests(VendorApiBase):
    def setUp(self):
        super().setUp()
        cache.delete(f'vendor_cust_create:{self.a.pk}')
        self.url = reverse('vendor_api_customer_create')

    def create(self, body, profile=None):
        return self.client.post(self.url, json.dumps(body), content_type='application/json',
                                **self.bearer(profile or self.a))

    def test_requires_login(self):
        r = self.client.post(self.url, json.dumps({'name': 'Ahmed Khan', 'phone': NEW_PHONE}),
                             content_type='application/json')
        self.assertEqual(r.status_code, 401)
        self.assertFalse(Customer.objects.filter(contact_number=normalize_phone(NEW_PHONE)).exists())

    def test_get_not_allowed(self):
        self.assertEqual(self.client.get(self.url, **self.bearer(self.a)).status_code, 405)

    def test_creates_account_that_can_log_in(self):
        r = self.create({'name': 'Ahmed Khan', 'phone': NEW_PHONE})
        self.assertEqual(r.status_code, 201)
        d = r.json()
        self.assertTrue(d['ok'])
        pw = d['temp_password']
        self.assertGreaterEqual(len(pw), 8)
        self.assertIn(pw, d['message_text'])
        self.assertTrue(d['whatsapp_url'].startswith('https://wa.me/92' + NEW_PHONE[1:]))
        c = Customer.objects.get(contact_number=normalize_phone(NEW_PHONE))
        self.assertEqual(c.name, 'Ahmed Khan')
        prof = CustomerProfile.objects.get(customer=c)
        self.assertFalse(prof.phone_verified)
        self.assertTrue(prof.user.check_password(pw))
        # the customer logs in through the normal customer API with phone + temporary password
        login = self.client.post(reverse('customer_api_login'), json.dumps({'phone': NEW_PHONE, 'password': pw}),
                                 content_type='application/json')
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.json()['token'])

    @override_settings(CUSTOMER_APP_DOWNLOAD_URL='https://example.com/customer.apk')
    def test_message_includes_app_download_link_when_configured(self):
        d = self.create({'name': 'Ahmed Khan', 'phone': NEW_PHONE}).json()
        self.assertIn('Open the shop: https://example.com/customer.apk', d['message_text'])
        self.assertIn('example.com', d['whatsapp_url'])

    @override_settings(CUSTOMER_APP_DOWNLOAD_URL='')
    def test_message_has_no_download_line_when_not_configured(self):
        d = self.create({'name': 'Ahmed Khan', 'phone': NEW_PHONE}).json()
        self.assertNotIn('Open the shop', d['message_text'])

    def test_password_is_not_stored_or_logged(self):
        with self.assertLogs('app.customer.views_vendor_api', level='INFO') as logs:
            d = self.create({'name': 'Ahmed Khan', 'phone': NEW_PHONE}).json()
        self.assertNotIn(d['temp_password'], '\n'.join(logs.output))

    def test_optional_address_creates_default_address(self):
        r = self.create({'name': 'Sara Bibi', 'phone': NEW_PHONE, 'address': 'House 5, Street 2, Block A', 'city': 'Khanewal'})
        self.assertEqual(r.status_code, 201)
        c = Customer.objects.get(contact_number=normalize_phone(NEW_PHONE))
        addr = CustomerAddress.objects.get(customer=c)
        self.assertTrue(addr.is_default)
        self.assertEqual(addr.city, 'Khanewal')

    def test_address_without_city_rejected(self):
        r = self.create({'name': 'Sara Bibi', 'phone': NEW_PHONE, 'address': 'House 5, Street 2, Block A'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'address')
        self.assertFalse(Customer.objects.filter(contact_number=normalize_phone(NEW_PHONE)).exists())

    def test_validation(self):
        self.assertEqual(self.create({'name': 'Al', 'phone': NEW_PHONE}).json()['code'], 'name')
        self.assertEqual(self.create({'name': 'Ahmed Khan', 'phone': '12345'}).json()['code'], 'phone')
        self.assertEqual(self.create({'name': 'Ahmed Khan'}).json()['code'], 'phone')

    def test_existing_phone_returns_409_and_changes_nothing(self):
        self.assertEqual(self.create({'name': 'Ahmed Khan', 'phone': NEW_PHONE}).status_code, 201)
        users = User.objects.count()
        r = self.create({'name': 'Someone Else', 'phone': NEW_PHONE})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()['code'], 'phone_exists')
        self.assertNotIn('temp_password', r.json())
        self.assertEqual(User.objects.count(), users)

    def test_existing_erp_customer_without_account_is_not_taken_over(self):
        Customer.objects.create(name='Walk In', contact_number=normalize_phone(NEW_PHONE))
        r = self.create({'name': 'Ahmed Khan', 'phone': NEW_PHONE})
        self.assertEqual(r.status_code, 409)
        self.assertFalse(CustomerProfile.objects.filter(customer__contact_number=normalize_phone(NEW_PHONE)).exists())

    def test_passwords_differ_each_time(self):
        a = self.create({'name': 'Ahmed Khan', 'phone': NEW_PHONE}).json()['temp_password']
        b = self.create({'name': 'Bilal Khan', 'phone': '03123456780'}).json()['temp_password']
        self.assertNotEqual(a, b)

    @override_settings(VENDOR_CUSTOMER_CREATE_PER_DAY=2)
    def test_daily_limit_counts_every_attempt(self):
        self.assertEqual(self.create({'name': 'Ahmed Khan', 'phone': NEW_PHONE}).status_code, 201)
        self.assertEqual(self.create({'name': 'Ahmed Khan', 'phone': NEW_PHONE}).status_code, 409)
        r = self.create({'name': 'Bilal Khan', 'phone': '03123456780'})
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()['code'], 'rate_limited')

    def test_orders_only_staff_cannot_use_it(self):
        user = User.objects.create_user('staff_orders_u', 'so@x.com', PASSWORD)
        rec = VendorStaff.objects.create(store=self.a, user=user, name='Orders Guy', phone='+923009990001', role='orders')
        hdr = {'HTTP_AUTHORIZATION': 'Bearer ' + _make_staff_token(rec)}
        r = self.client.post(self.url, json.dumps({'name': 'Ahmed Khan', 'phone': NEW_PHONE}),
                             content_type='application/json', **hdr)
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Customer.objects.filter(contact_number=normalize_phone(NEW_PHONE)).exists())

    def test_manager_staff_can_use_it(self):
        user = User.objects.create_user('staff_mgr_u', 'sm@x.com', PASSWORD)
        rec = VendorStaff.objects.create(store=self.a, user=user, name='Manager Guy', phone='+923009990002', role='manager')
        hdr = {'HTTP_AUTHORIZATION': 'Bearer ' + _make_staff_token(rec)}
        r = self.client.post(self.url, json.dumps({'name': 'Ahmed Khan', 'phone': NEW_PHONE}),
                             content_type='application/json', **hdr)
        self.assertEqual(r.status_code, 201)
