"""Django test - Part B Step 13: Misaal 2 poori (asli code se) + Dena-Lena screens (banner, tab, dashboard card).

Copy to app/tests_source_loan_scenario.py aur chalao:  python manage.py test app.tests_source_loan_scenario
NOTE: Django install ke baghair likha gaya - field naam alag hon to setUp theek karo (assertions asal cheez hain).

Misaal 2:  A cash 5,000 -> 3,000 -> 3,000 -> 5,000 ;  B 0 -> 2,000 -> 3,000 -> 1,000 ;  dena 2,000 -> 0.
"""
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from app.models import CashBalance, IncomeSource, SourceCash, SourceDue
from app.utils import source_cash, source_due


class LoanScenarioTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('boss', 'b@x.com', 'pw')
        self.client.force_login(self.user)
        CashBalance.update_balance(D('100000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Root')
        self.a = IncomeSource.objects.create(name='Source A', parent=self.root)
        self.b = IncomeSource.objects.create(name='Source B', parent=self.root)
        CashBalance.update_balance(D('5000'), 'sale', shares={self.a.id: D('5000')}, origin='sales')
        self.total0 = CashBalance.objects.get(id=1).balance + source_cash.total_pockets()

    def pocket(self, s):
        r = SourceCash.objects.filter(source=s).first()
        return r.balance if r else D('0')

    def owed(self):
        rows = list(SourceDue.objects.values_list('lender_id', 'borrower_id', 'kind', 'amount'))
        return source_due.pair_balance(rows, self.a.id, self.b.id)

    def loan(self, kind, amount):
        return self.client.post(reverse('income_loan_add', args=[self.b.pk]),
                                {'kind': kind, 'lender': self.a.pk, 'amount': amount, 'entry_date': '2026-12-01'})

    def state(self):
        return (self.pocket(self.a), self.pocket(self.b), self.owed())

    def test_misaal_2_poori(self):
        self.assertEqual(self.state(), (D('5000'), D('0'), D('0')))
        self.loan('lend', '2000')                                              # B ne A se 2,000 liye
        self.assertEqual(self.state(), (D('3000'), D('2000'), D('2000')))
        # B maal 2,000 ka kharid kar 3,000 mein becha: B ke cash mein +1,000 munafa (maal ka profit)
        CashBalance.update_balance(D('3000'), 'sale', shares={self.b.id: D('3000')}, origin='sales')
        CashBalance.update_balance(D('2000'), 'purchase', shares={self.b.id: D('2000')}, origin='purchase')
        self.assertEqual(self.state(), (D('3000'), D('3000'), D('2000')))
        self.loan('repay', '2000')                                             # B ne A ko 2,000 wapas diye
        self.assertEqual(self.state(), (D('5000'), D('1000'), D('0')))         # A ka asal wapas, 1,000 B ka profit
        # Udhaar income / profit nahi: total (main + pockets) sirf bikri ke 1,000 profit se barha
        self.assertEqual(CashBalance.objects.get(id=1).balance + source_cash.total_pockets(), self.total0 + D('1000'))

    def test_detail_page_shows_dena_lena(self):
        self.loan('lend', '2000')
        resp_b = self.client.get(reverse('income_source_detail', args=[self.b.pk]))
        self.assertEqual(resp_b.status_code, 200)
        self.assertContains(resp_b, 'Doosre sources ko Rs. 2,000.00 dena hai')          # banner (B ko dena hai)
        self.assertContains(resp_b, 'id="loans"')
        self.assertNotContains(resp_b, 'Doosron se Rs.')
        self.assertEqual([r['source'].pk for r in resp_b.context['loan_by']], [self.a.pk])
        self.assertEqual(resp_b.context['loan_by_total'], D('2000.00'))
        self.assertEqual(resp_b.context['loan_ledger'][0]['label'], 'Udhaar liya')
        resp_a = self.client.get(reverse('income_source_detail', args=[self.a.pk]))
        self.assertContains(resp_a, 'Doosron se Rs. 2,000.00 lena hai')                  # banner (A ko lena hai)
        self.assertEqual([r['source'].pk for r in resp_a.context['loan_to']], [self.b.pk])
        self.assertEqual(resp_a.context['loan_ledger'][0]['label'], 'Udhaar diya')
        self.loan('repay', '2000')
        resp_b = self.client.get(reverse('income_source_detail', args=[self.b.pk]))
        self.assertNotContains(resp_b, 'Doosre sources ko Rs.')                          # raqam zero: banner nahi
        self.assertEqual(resp_b.context['loan_ledger'][0]['label'], 'Wapas diya')
        resp_a = self.client.get(reverse('income_source_detail', args=[self.a.pk]))
        self.assertEqual(resp_a.context['loan_ledger'][0]['label'], 'Wapsi mili')

    def test_form_partners_exclude_parent(self):
        resp = self.client.get(reverse('income_source_detail', args=[self.b.pk]))
        ids = [p['source'].pk for p in resp.context['loan_partners']]
        self.assertIn(self.a.pk, ids)                                                    # sibling theek
        self.assertNotIn(self.root.pk, ids)                                              # parent: ParentDue se
        self.assertNotIn(self.b.pk, ids)

    def test_dashboard_card(self):
        resp = self.client.get(reverse('income_dashboard'))
        self.assertNotContains(resp, 'Sources ke beech udhaar')                          # udhaar nahi to card nahi
        self.loan('lend', '2000')
        resp = self.client.get(reverse('income_dashboard'))
        self.assertContains(resp, 'Sources ke beech udhaar')
        self.assertEqual((resp.context['loan_total_due'], resp.context['loan_total_recv']), (D('2000.00'), D('2000.00')))
        self.assertEqual([(p['lender'].pk, p['borrower'].pk) for p in resp.context['loan_pairs']], [(self.a.pk, self.b.pk)])

    def test_cash_tab_ledger_lafz(self):
        self.loan('lend', '2000')
        resp = self.client.get(reverse('income_source_detail', args=[self.b.pk]))
        self.assertEqual(resp.context['pocket']['ledger'][0]['label'], 'Udhaar liya')
        resp = self.client.get(reverse('income_source_detail', args=[self.a.pk]))
        self.assertEqual(resp.context['pocket']['ledger'][0]['label'], 'Udhaar diya')
