"""
Guest Step 8: abuse monitoring report (orders/guest-abuse/), "Shak wala" badge, Block button, OTP sakhti.

Run:  python manage.py test app.tests_suite.tests_guest_abuse -v 2
"""
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import override_settings
from django.urls import reverse
from django.utils.timezone import now

from app.customer import guest_abuse
from app.models import BlockedIdentity, Customer, SaleOrder
from app.tests_suite.tests_guest_order import GuestBase

PHONE = '+923451234567'
REPORT = 'guest_abuse_report'
BLOCK = 'guest_abuse_block'


class AbuseBase(GuestBase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser('boss', 'boss@example.com', 'pass12345')

    def place(self, phone=PHONE, **extra):
        r = self.order(phone=phone, **extra)
        self.assertEqual(r.status_code, 201, r.content)
        order = SaleOrder.objects.get(pk=r.json()['order']['id'])
        # 30 second wali duplicate hifazat se bahar
        SaleOrder.objects.filter(pk=order.pk).update(created_at=now() - timedelta(minutes=5))
        return SaleOrder.objects.get(pk=order.pk)

    def finish(self, order, status, reject_reason=''):
        SaleOrder.objects.filter(pk=order.pk).update(status=status, reject_reason=reject_reason)

    def row(self, phone=PHONE):
        return next((r for r in guest_abuse.phone_stats() if r['phone'] == phone), None)


class StatsTests(AbuseBase):
    def test_counts_per_phone(self):
        a = self.place(); b = self.place(); c = self.place(); d = self.place()
        self.finish(a, 'delivered')
        self.finish(b, 'cancelled')                                  # customer / admin ne cancel
        self.finish(c, 'cancelled', 'Store ne jawab nahi diya')      # reject
        r = self.row()
        self.assertEqual((r['total'], r['delivered'], r['cancelled'], r['rejected'], r['open']), (4, 1, 1, 1, 1))
        self.assertFalse(r['suspect'])

    def test_three_bad_orders_make_suspect(self):
        for i in range(3):
            self.finish(self.place(), 'cancelled')
        r = self.row()
        self.assertTrue(r['suspect'])
        self.assertFalse(r['blocked'])            # khud block nahi hota
        self.assertFalse(BlockedIdentity.objects.exists())

    def test_delivered_orders_never_make_suspect(self):
        for i in range(4):
            self.finish(self.place(), 'delivered')
        self.assertFalse(self.row()['suspect'])

    @override_settings(GUEST_SUSPECT_ORDERS=2)
    def test_threshold_setting(self):
        for i in range(2):
            self.finish(self.place(), 'cancelled')
        self.assertTrue(self.row()['suspect'])

    def test_old_orders_outside_window_ignored(self):
        for i in range(3):
            o = self.place()
            self.finish(o, 'cancelled')
            SaleOrder.objects.filter(pk=o.pk).update(created_at=now() - timedelta(days=45))
        self.assertIsNone(self.row())

    def test_registered_customer_orders_not_counted(self):
        o = self.place()
        o.customer.customer_code = 'CUS-00001'
        o.customer.save(update_fields=['customer_code'])
        self.assertIsNone(self.row())


class ReportPageTests(AbuseBase):
    def bad(self, n=3):
        for i in range(n):
            self.finish(self.place(), 'cancelled')

    def test_page_needs_login(self):
        self.assertEqual(self.client.get(reverse(REPORT)).status_code, 302)

    def test_page_shows_phone_and_badge(self):
        self.bad()
        self.client.force_login(self.admin)
        r = self.client.get(reverse(REPORT))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, PHONE)
        self.assertContains(r, 'Shak wala')

    def test_suspect_filter(self):
        self.bad()
        self.finish(self.place(phone='03007654321'), 'delivered')
        self.client.force_login(self.admin)
        r = self.client.get(reverse(REPORT) + '?show=suspect')
        self.assertContains(r, PHONE)
        self.assertNotContains(r, '+923007654321')

    def test_user_without_permission_denied(self):
        u = User.objects.create_user('plain', 'p@example.com', 'pass12345')
        self.client.force_login(u)
        self.assertNotEqual(self.client.get(reverse(REPORT)).status_code, 200)


class BlockButtonTests(AbuseBase):
    def test_block_button_blocks_guest_phone(self):
        o = self.place()
        self.client.force_login(self.admin)
        r = self.client.post(reverse(BLOCK), {'customer_id': o.customer_id, 'reason': 'fake'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(BlockedIdentity.objects.filter(kind='phone', is_active=True, source='guest').exists())
        self.assertTrue(self.row()['blocked'])

    def test_cannot_block_registered_customer(self):
        o = self.place()
        o.customer.customer_code = 'CUS-00002'
        o.customer.save(update_fields=['customer_code'])
        self.client.force_login(self.admin)
        self.client.post(reverse(BLOCK), {'customer_id': o.customer_id})
        self.assertFalse(BlockedIdentity.objects.exists())

    def test_block_is_post_only_and_needs_login(self):
        self.assertEqual(self.client.post(reverse(BLOCK), {}).status_code, 302)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse(BLOCK)).status_code, 405)


class StrictOtpTests(AbuseBase):
    def test_strict_otp_only_when_setting_on_and_suspect(self):
        for i in range(3):
            self.finish(self.place(), 'cancelled')
        self.assertFalse(guest_abuse.strict_otp_for(PHONE))                    # setting band
        with override_settings(GUEST_OTP_SUSPECT_ALWAYS=True):
            self.assertTrue(guest_abuse.strict_otp_for(PHONE))
            self.assertFalse(guest_abuse.strict_otp_for('+923007654321'))        # saaf phone par nahi
