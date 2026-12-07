"""Django test - Part B Step 12: income_loan_add / income_loan_delete (udhaar liya / wapas diya / galti theek).

Copy to app/tests_source_loan_views.py aur chalao:  python manage.py test app.tests_source_loan_views
NOTE: Django install ke baghair likha gaya - field naam alag hon to setUp theek karo (assertions asal cheez hain).
"""
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from app.models import CashBalance, IncomeSource, SourceCash, SourceDue
from app.utils import source_cash, source_due


class LoanViewsTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('boss', 'b@x.com', 'pw')
        self.client.force_login(self.user)
        CashBalance.update_balance(D('100000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Root')
        self.a = IncomeSource.objects.create(name='A', parent=self.root)
        self.b = IncomeSource.objects.create(name='B', parent=self.root)
        CashBalance.update_balance(D('5000'), 'sale', shares={self.a.id: D('5000')}, origin='sales')   # A = 5,000
        self.total0 = CashBalance.objects.get(id=1).balance + source_cash.total_pockets()

    def pocket(self, s):
        r = SourceCash.objects.filter(source=s).first()
        return r.balance if r else D('0')

    def owed(self):
        rows = list(SourceDue.objects.values_list('lender_id', 'borrower_id', 'kind', 'amount'))
        return source_due.pair_balance(rows, self.a.id, self.b.id)

    def post(self, kind, amount, lender=None, borrower=None):
        return self.client.post(reverse('income_loan_add', args=[(borrower or self.b).pk]),
                                {'kind': kind, 'lender': (lender or self.a).pk, 'amount': amount,
                                 'entry_date': '2026-12-01', 'note': 'test'})

    def msgs(self, resp):
        return ' | '.join(str(m) for m in get_messages(resp.wsgi_request))

    def test_udhaar_then_wapsi(self):                        # Part B aakhri jaanch 1 aur 3
        self.post('lend', '2000')
        self.assertEqual((self.pocket(self.a), self.pocket(self.b), self.owed()), (D('3000'), D('2000'), D('2000')))
        self.post('repay', '2000')
        self.assertEqual((self.pocket(self.a), self.pocket(self.b), self.owed()), (D('5000'), D('0'), D('0')))
        self.assertEqual(CashBalance.objects.get(id=1).balance + source_cash.total_pockets(), self.total0)

    def test_lend_more_than_lender_has_refused(self):        # jaanch 4
        resp = self.post('lend', '9000')
        self.assertEqual((self.pocket(self.a), self.pocket(self.b), SourceDue.objects.count()),
                         (D('5000'), D('0'), 0))
        self.assertIn('5,000.00', self.msgs(resp))

    def test_repay_more_than_owed_refused(self):             # jaanch 5
        self.post('lend', '2000')
        resp = self.post('repay', '5000')
        self.assertIn('Sirf Rs. 2,000.00 dena baqi hai', self.msgs(resp))
        self.assertEqual((self.pocket(self.b), self.owed()), (D('2000'), D('2000')))

    def test_repay_more_than_borrower_cash_refused(self):
        self.post('lend', '2000')
        source_cash.post(self.b.id, D('1500'), False, None, 'kharch', 'purchase')       # B ke paas 500 bache
        resp = self.post('repay', '1000')
        self.assertIn('hi hain', self.msgs(resp))
        self.assertEqual(self.owed(), D('2000'))

    def test_parent_child_pair_refused(self):
        resp = self.post('lend', '100', lender=self.root, borrower=self.a)
        self.assertIn('Parent ka paisa', self.msgs(resp))
        self.assertEqual(SourceDue.objects.count(), 0)

    def test_bad_amount_and_self(self):
        for amount in ('', '0', '-5', 'abc'):
            self.post('lend', amount)
        self.post('lend', '10', lender=self.b)               # khud se udhaar
        self.assertEqual(SourceDue.objects.count(), 0)

    def test_delete_lend_reverses_cash(self):
        self.post('lend', '2000')
        row = SourceDue.objects.get()
        self.client.post(reverse('income_loan_delete', args=[row.pk]))
        self.assertEqual((self.pocket(self.a), self.pocket(self.b), SourceDue.objects.count()), (D('5000'), D('0'), 0))
        self.assertEqual(CashBalance.objects.get(id=1).balance + source_cash.total_pockets(), self.total0)

    def test_delete_lend_refused_when_repaid_or_spent(self):
        self.post('lend', '2000'); self.post('repay', '500')
        lend = SourceDue.objects.get(kind='lend')
        resp = self.client.post(reverse('income_loan_delete', args=[lend.pk]))
        self.assertIn('Delete nahi ho sakta', self.msgs(resp))                  # pehle wapsi delete karni paregi
        self.assertEqual(SourceDue.objects.count(), 2)
        repay = SourceDue.objects.get(kind='repay')
        self.client.post(reverse('income_loan_delete', args=[repay.pk]))        # wapsi delete: paisa B ko wapas
        self.assertEqual((self.pocket(self.a), self.pocket(self.b), self.owed()), (D('3000'), D('2000'), D('2000')))
        source_cash.post(self.b.id, D('1500'), False, None, 'kharch', 'purchase')
        resp = self.client.post(reverse('income_loan_delete', args=[lend.pk]))  # B ke paas paisa nahi -> ulta nahi ho sakta
        self.assertIn('Delete nahi hua', self.msgs(resp))
        self.assertEqual(SourceDue.objects.count(), 1)

    def test_get_not_allowed(self):
        self.assertEqual(self.client.get(reverse('income_loan_add', args=[self.b.pk])).status_code, 405)
