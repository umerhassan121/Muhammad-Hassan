"""
Ledger bina `post_ledger --setup` ke (naya install): sale / purchase phir bhi khate mein aani chahiye.
Purane sale / purchase flow tests dobara chalte hain, magar shuru mein koi khata mapping nahi hoti.
"""
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

from app import posting
from app.ledger.signals_gl import gl_paused
from app.models import GLPosting, PostingRule

from . import tests_purchase_flow as pur
from . import tests_sale_flow as sale


class NoSetup:
    """Sirf purane test ke setUp wali `setup_defaults()` call rokta hai; app ka apna code asli rehta hai."""
    def setUp(self):
        with mock.patch.object(pur, 'posting'), mock.patch.object(sale, 'posting'):
            super().setUp()


class PurchaseNoSetupTests(NoSetup, pur.PurchaseTests):
    pass


class PurchaseReturnNoSetupTests(NoSetup, pur.PurchaseReturnTests):
    pass


class SaleNoSetupTests(NoSetup, sale.SaleTests):
    pass


class SaleReturnNoSetupTests(NoSetup, sale.SaleReturnTests):
    pass


class AccountLookupTests(TestCase):
    def test_existing_mapping_is_never_changed(self):
        posting.setup_defaults()
        mine = posting.account_for('bank')
        PostingRule.objects.filter(key='cash').update(account=mine)
        PostingRule.objects.filter(key='inventory').delete()
        self.assertEqual(posting.account_for('inventory').code, 'GL-1200')
        self.assertEqual(posting.account_for('cash'), mine)

    def test_unknown_key_still_raises(self):
        with self.assertRaises(posting.PostingError):
            posting.account_for('no_such_key')
        self.assertFalse(PostingRule.objects.exists())

    def test_payment_method_falls_back_to_default_account(self):
        self.assertEqual(posting.method_account('Cash').code, 'GL-1010')
        self.assertEqual(posting.method_account('Easypaisa').code, 'GL-1020')


class BackfillMissedBillsTests(NoSetup, pur.PurchaseFlowBase):
    def test_backfill_books_a_missed_purchase_once(self):
        with gl_paused():                                   # the bill is saved but never reaches the ledger
            bill = self.make_purchase()
        self.assertFalse(GLPosting.objects.filter(source_type='purchase').exists())
        for _ in range(2):
            call_command('post_ledger', backfill=True, stdout=StringIO())
        self.assertEqual(GLPosting.objects.filter(source_type='purchase', source_id=bill.pk, is_active=True).count(), 1)
        self.assertEqual(self.net('payable', self.vendor), Decimal('-1000.00'))
        self.assert_books_balance()
