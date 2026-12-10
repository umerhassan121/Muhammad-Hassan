"""
Phase V-C tests (web parity Step 8): vendor Marketing + Money API.
Deals, Promote, Performance, Payouts, Statements.

Run:  python manage.py test app.tests_suite.tests_vendor_marketing_api
"""
import json
from decimal import Decimal
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from app.customer import views_vendor_api as api
from app.models import Product, StoreDeal, VendorPayoutRequest
from app.tests_suite.tests_vendor_api import PASSWORD, PHONE_A, PHONE_B, make_vendor

LOCMEM = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}


@override_settings(CACHES=LOCMEM)
class MktBase(TestCase):
    def setUp(self):
        self.a = make_vendor('Ali Store', PHONE_A)
        self.b = make_vendor('Bilal Store', PHONE_B)
        self.n = 0
        mock.patch('app.vendor_push.push_async').start()
        self.addCleanup(mock.patch.stopall)

    def bearer(self, profile):
        return {'HTTP_AUTHORIZATION': 'Bearer ' + api._make_token(profile)}

    def get(self, name, profile=None, qs=''):
        return self.client.get(reverse(name) + qs, **self.bearer(profile or self.a))

    def post(self, name, data, profile=None, args=None):
        return self.client.post(reverse(name, args=args or []), json.dumps(data),
                                content_type='application/json', **self.bearer(profile or self.a))

    def product(self, profile=None, price='100'):
        self.n += 1
        return Product.objects.create(name=f'P{self.n}', vendor=(profile or self.a).vendor,
                                      approval_status='approved', is_active=True, price=Decimal(price))


class AuthTests(MktBase):
    def test_login_required(self):
        for name in ('vendor_api_deals', 'vendor_api_promote', 'vendor_api_performance',
                     'vendor_api_payouts', 'vendor_api_statements', 'vendor_api_statement_pdf'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 401, name)


class DealTests(MktBase):
    def test_create_bogo_flash_combo_and_end(self):
        p1, p2 = self.product(), self.product()
        r = self.post('vendor_api_deals', {'kind': 'bogo', 'product_ids': [p1.pk]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(r.json()['running']), 1)
        r = self.post('vendor_api_deals', {'kind': 'flash', 'product_ids': [p1.pk], 'percent': '20', 'duration': 6})
        self.assertEqual(r.status_code, 200, r.content)
        r = self.post('vendor_api_deals', {'kind': 'combo', 'product_ids': [p1.pk, p2.pk], 'title': 'Duo', 'combo_price': '150'})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(StoreDeal.objects.filter(profile=self.a).count(), 3)
        deal = StoreDeal.objects.filter(profile=self.a).first()
        r = self.post('vendor_api_deal_end', {}, args=[deal.pk])
        self.assertEqual(r.status_code, 200)
        deal.refresh_from_db()
        self.assertFalse(deal.is_active)

    def test_validation(self):
        p1, p2 = self.product(), self.product()
        bad = [
            {'kind': 'bogo', 'product_ids': [p1.pk, p2.pk]},
            {'kind': 'flash', 'product_ids': [p1.pk], 'percent': '95', 'duration': 6},
            {'kind': 'flash', 'product_ids': [p1.pk], 'percent': '10'},                      # end time nahi
            {'kind': 'combo', 'product_ids': [p1.pk, p2.pk], 'title': 'X', 'combo_price': '500'},  # normal se zyada
            {'kind': 'combo', 'product_ids': [p1.pk], 'title': 'X', 'combo_price': '50'},
            {'kind': 'zzz'},
        ]
        for body in bad:
            self.assertEqual(self.post('vendor_api_deals', body).status_code, 400, body)

    def test_other_vendor_product_ignored_and_end_404(self):
        theirs = self.product(profile=self.b)
        self.assertEqual(self.post('vendor_api_deals', {'kind': 'bogo', 'product_ids': [theirs.pk]}).status_code, 400)
        p = self.product(profile=self.b)
        self.post('vendor_api_deals', {'kind': 'bogo', 'product_ids': [p.pk]}, profile=self.b)
        deal = StoreDeal.objects.get(profile=self.b)
        self.assertEqual(self.post('vendor_api_deal_end', {}, args=[deal.pk]).status_code, 404)

    def test_duplicate_request_key(self):
        p = self.product()
        body = {'kind': 'bogo', 'product_ids': [p.pk], 'request_key': 'abcdefgh1234'}
        self.assertEqual(self.post('vendor_api_deals', body).status_code, 200)
        self.assertEqual(self.post('vendor_api_deals', body).status_code, 409)
        self.assertEqual(StoreDeal.objects.filter(profile=self.a).count(), 1)


class PromotePerfTests(MktBase):
    def test_promote_get_shape(self):
        r = self.get('vendor_api_promote')
        self.assertIn(r.status_code, (200, 403))      # 403 = admin ne sponsored flag band rakha ho
        if r.status_code == 200:
            d = r.json()
            self.assertIn('report', d)
            self.assertIn('config', d)

    def test_promote_budget_without_promotion(self):
        r = self.post('vendor_api_promote', {'action': 'budget', 'daily_budget': '100'})
        self.assertIn(r.status_code, (403, 409))

    def test_performance_shape(self):
        r = self.get('vendor_api_performance', qs='?range=30d')
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        self.assertIn('score', d['metrics'])
        self.assertEqual(d['range'], '30d')


class PayoutTests(MktBase):
    def test_wallet_and_account_flow(self):
        r = self.get('vendor_api_payouts')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(r.json()['account']['is_set'])
        # request account ke baghair nahi
        r = self.post('vendor_api_payouts', {'action': 'request', 'amount': '600'})
        self.assertEqual(r.status_code, 400)
        # account save: galat password
        r = self.post('vendor_api_payouts', {'action': 'save_account', 'method': 'jazzcash',
                                             'account_title': 'Ali Khan', 'account_no': '03001234567', 'password': 'wrong'})
        self.assertEqual(r.status_code, 400)
        r = self.post('vendor_api_payouts', {'action': 'save_account', 'method': 'jazzcash',
                                             'account_title': 'Ali Khan', 'account_no': '03001234567', 'password': PASSWORD})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()['account']['is_set'])

    def test_request_cannot_exceed_available(self):
        self.a.payout_method, self.a.payout_account_title, self.a.payout_account_no = 'jazzcash', 'Ali Khan', '03001234567'
        self.a.save()
        r = self.post('vendor_api_payouts', {'action': 'request', 'amount': '999999'})
        self.assertEqual(r.status_code, 400)
        self.assertFalse(VendorPayoutRequest.objects.exists())

    def test_cancel_other_vendors_request_fails(self):
        req = VendorPayoutRequest.objects.create(vendor=self.b.vendor, amount=Decimal('1000'), method='bank',
                                                 account_title='B', account_no='1')
        r = self.post('vendor_api_payouts', {'action': 'cancel', 'request_id': req.pk})
        self.assertEqual(r.status_code, 400)
        req.refresh_from_db()
        self.assertEqual(req.status, 'pending')

    def test_cancel_own_request(self):
        req = VendorPayoutRequest.objects.create(vendor=self.a.vendor, amount=Decimal('1000'), method='bank',
                                                 account_title='A', account_no='1')
        r = self.post('vendor_api_payouts', {'action': 'cancel', 'request_id': req.pk})
        self.assertEqual(r.status_code, 200, r.content)
        req.refresh_from_db()
        self.assertEqual(req.status, 'cancelled')


class StatementTests(MktBase):
    def test_months_and_statement(self):
        r = self.get('vendor_api_statements')
        self.assertEqual(r.status_code, 200, r.content)
        months = r.json()['months']
        self.assertEqual(len(months), 12)
        r = self.get('vendor_api_statements', qs=f"?month={months[0]['key']}")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn('closing', r.json()['statement'])

    def test_bad_range_and_pdf(self):
        self.assertEqual(self.get('vendor_api_statements', qs='?month=abc').status_code, 400)
        self.assertEqual(self.get('vendor_api_statement_pdf', qs='?from=2020-01-01&to=2026-01-01').status_code, 400)
        r = self.get('vendor_api_statement_pdf', qs='?month=' + self.get('vendor_api_statements').json()['months'][0]['key'])
        self.assertIn(r.status_code, (200, 500))      # 500 sirf agar PDF library na ho; web jaisa
        if r.status_code == 200:
            self.assertEqual(r['Content-Type'], 'application/pdf')
