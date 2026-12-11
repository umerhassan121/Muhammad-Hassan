"""One-tap login link sent to a customer created by a vendor.

Run:  python manage.py test app.tests_suite.tests_magic_login
"""
import json

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse

from app.customer.views_customer_auth import normalize_phone
from app.customer.views_magic_login import make_login_token
from app.models import Customer
from app.tests_suite.tests_vendor_api import VendorApiBase

NEW_PHONE = '03123456780'


class _Base(VendorApiBase):
    def setUp(self):
        super().setUp()
        cache.delete(f'vendor_cust_create:{self.a.pk}')
        cache.clear()
        r = self.client.post(reverse('vendor_api_customer_create'),
                             json.dumps({'name': 'Ahmed Khan', 'phone': NEW_PHONE}),
                             content_type='application/json', **self.bearer(self.a))
        self.assertEqual(r.status_code, 201)
        self.created = r.json()
        self.customer = Customer.objects.get(contact_number=normalize_phone(NEW_PHONE))
        self.user = self.customer.portal_profile.user
        self.path = self.created['login_link'].split(settings.SITE_URL, 1)[1]


class MagicLoginTests(_Base):

    def test_message_contains_link_and_password_fallback(self):
        d = self.created
        self.assertTrue(d['login_link'].startswith(settings.SITE_URL + '/shop/magic/'))
        self.assertIn(d['login_link'], d['message_text'])
        self.assertIn(d['temp_password'], d['message_text'])

    def test_get_does_not_log_in_and_does_not_use_up_the_link(self):
        r = self.client.get(self.path)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(self.client.get(self.path).status_code, 200)

    def test_post_logs_in_once(self):
        r = self.client.post(self.path)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)
        self.client.logout()
        again = self.client.post(self.path)          # already used
        self.assertEqual(again.status_code, 400)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_password_change_kills_link(self):
        self.user.set_password('Another#Pass123')
        self.user.save()
        self.assertEqual(self.client.post(self.path).status_code, 400)

    def test_tampered_token_rejected(self):
        bad = reverse('customer_magic_login', args=[self.path.split('/')[-2][:-3] + 'abc'])
        self.assertEqual(self.client.post(bad).status_code, 400)

    def test_staff_account_cannot_use_link(self):
        staff = User.objects.create_user('boss', password='Xx#12345678', is_staff=True)
        self.assertEqual(make_login_token(staff), '')          # no customer profile -> no token
        self.user.is_staff = True
        self.user.save()
        self.assertEqual(self.client.post(self.path).status_code, 400)


    def test_customer_login_lasts_until_logout(self):
        self.client.post(self.path)
        self.assertGreater(self.client.session.get_expiry_age(), 300 * 24 * 3600)   # about a year, not the 1-day default
        self.client.get(reverse('customer_logout'))
        self.assertNotIn('_auth_user_id', self.client.session)


class ResendLinkTests(_Base):
    """Resending a link from the vendor app (only for a customer who has never logged in)."""

    def resend(self, phone=NEW_PHONE, profile=None):
        return self.client.post(reverse('vendor_api_customer_resend_link'), json.dumps({'phone': phone}),
                                content_type='application/json', **self.bearer(profile or self.a))

    def test_new_link_for_unused_account_works(self):
        r = self.resend()
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertIn(d['login_link'], d['message_text'])
        self.assertNotIn('Password', d['message_text'])
        path = d['login_link'].split(settings.SITE_URL, 1)[1]
        self.assertEqual(self.client.post(path).status_code, 302)

    def test_used_account_is_refused(self):
        self.client.post(self.path)               # the customer logs in
        self.client.logout()
        r = self.resend()
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['code'], 'not_eligible')

    def test_old_account_is_refused(self):
        from datetime import timedelta
        from django.utils import timezone
        User.objects.filter(pk=self.user.pk).update(date_joined=timezone.now() - timedelta(days=30))
        self.assertEqual(self.resend().status_code, 403)

    def test_unknown_phone_and_login_required(self):
        self.assertEqual(self.resend('03990000000').status_code, 404)
        r = self.client.post(reverse('vendor_api_customer_resend_link'), json.dumps({'phone': NEW_PHONE}),
                             content_type='application/json')
        self.assertEqual(r.status_code, 401)
