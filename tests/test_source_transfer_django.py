"""Django test - Part B Step 11: source_cash.transfer_cash (child/root ke saare raaste) aur SourceDue model.

Copy to app/tests_source_transfer.py aur chalao:  python manage.py test app.tests_source_transfer
NOTE: Django install ke baghair likha gaya - field naam alag hon to setUp theek karo (assertions asal cheez hain).
"""
from decimal import Decimal as D

from django.core.exceptions import ValidationError
from django.test import TestCase

from app.models import CashBalance, CashSourceShare, IncomeSource, SourceCash, SourceDue
from app.utils import source_cash, source_due


class TransferCashTest(TestCase):
    def setUp(self):
        CashBalance.update_balance(D('100000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Root')
        self.root2 = IncomeSource.objects.create(name='Root2')
        self.a = IncomeSource.objects.create(name='A', parent=self.root)
        self.b = IncomeSource.objects.create(name='B', parent=self.root)
        CashBalance.update_balance(D('5000'), 'sale', shares={self.a.id: D('5000')}, origin='sales')   # A pocket 5,000
        CashBalance.update_balance(D('8000'), 'deposit', shares={self.root.id: D('8000')}, origin='entries')
        self.start_total = self.main() + source_cash.total_pockets()

    def main(self):
        return CashBalance.objects.get(id=1).balance

    def pocket(self, s):
        r = SourceCash.objects.filter(source=s).first()
        return r.balance if r else D('0')

    def test_child_to_child_misaal2(self):                      # PDF misaal 2: A 5,000 -> B se 2,000 udhaar
        source_cash.transfer_cash(self.a.id, self.b.id, D('2000'), None, 'udhaar', 'loan')
        self.assertEqual((self.pocket(self.a), self.pocket(self.b)), (D('3000'), D('2000')))
        source_cash.transfer_cash(self.b.id, self.a.id, D('2000'), None, 'wapsi', 'loan_repay')
        self.assertEqual((self.pocket(self.a), self.pocket(self.b)), (D('5000'), D('0')))
        self.assertEqual(self.main() + source_cash.total_pockets(), self.start_total)

    def test_child_to_root_and_back(self):
        main0 = self.main()
        source_cash.transfer_cash(self.a.id, self.root.id, D('1000'), None, 'x', 'loan')
        self.assertEqual((self.pocket(self.a), self.main()), (D('4000'), main0 + D('1000')))
        self.assertEqual(source_cash.root_cash(self.root.id), D('9000'))
        source_cash.transfer_cash(self.root.id, self.a.id, D('1000'), None, 'x', 'loan_repay')
        self.assertEqual((self.pocket(self.a), self.main()), (D('5000'), main0))
        self.assertEqual(self.main() + source_cash.total_pockets(), self.start_total)

    def test_root_to_root_changes_only_shares(self):
        main0 = self.main()
        source_cash.transfer_cash(self.root.id, self.root2.id, D('3000'), None, 'x', 'loan')
        self.assertEqual(self.main(), main0)
        self.assertEqual(source_cash.root_cash(self.root.id), D('5000'))
        self.assertEqual(source_cash.root_cash(self.root2.id), D('3000'))
        self.assertEqual(CashSourceShare.objects.filter(txn__isnull=True, origin__startswith='loan').count(), 2)

    def test_not_enough_cash_changes_nothing(self):
        for frm, to in ((self.a, self.b), (self.root, self.a), (self.root, self.root2)):
            with self.assertRaises(ValidationError):
                source_cash.transfer_cash(frm.id, to.id, D('99999'), None, 'x', 'loan')
        self.assertEqual(self.main() + source_cash.total_pockets(), self.start_total)
        self.assertEqual((self.pocket(self.a), self.pocket(self.b)), (D('5000'), D('0')))
        self.assertEqual(source_cash.root_cash(self.root.id), D('8000'))

    def test_bad_arguments(self):
        for args in ((self.a.id, self.a.id, D('10')), (self.a.id, self.b.id, D('0')), (self.a.id, None, D('10'))):
            with self.assertRaises(ValidationError):
                source_cash.transfer_cash(*args, user=None, text='x', kind='loan')

    def test_source_due_rows_and_balance(self):
        SourceDue.objects.create(lender=self.a, borrower=self.b, kind='lend', amount=D('2000'))
        SourceDue.objects.create(lender=self.a, borrower=self.b, kind='repay', amount=D('500'))
        rows = list(SourceDue.objects.values_list('lender_id', 'borrower_id', 'kind', 'amount'))
        self.assertEqual(source_due.owed_by(rows, self.b.id), {self.a.id: D('1500')})
        with self.assertRaises(ValidationError):
            SourceDue(lender=self.a, borrower=self.a, kind='lend', amount=D('5')).clean()
