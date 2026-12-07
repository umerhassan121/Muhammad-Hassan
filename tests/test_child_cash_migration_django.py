"""Django test - child cash plan Step 8: move_child_cash_to_pockets (muntaqili).

Copy to app/tests_child_cash_migration.py aur chalao:  python manage.py test app.tests_child_cash_migration
NOTE: Django install ke baghair likha gaya - field naam alag hon to setUp theek karo (assertions asal cheez hain).
"""
from datetime import datetime
from decimal import Decimal as D
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from app.models import (CashBalance, CashSourceShare, CashSourceTotal, CashTransaction, IncomeSource,
                        ParentDue, SourceCash, SourceCashTransaction)
from app.utils import child_cash_migration as mig
from app.utils import source_cash


class MoveChildCashTest(TestCase):
    def setUp(self):
        # Purane tareeqe ka hisaab (page 1 ki misaal): main 105,000; child ka hissa 15,000 - 10,000 + 10,000 - 10,000
        CashBalance.update_balance(D('105000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Parent')
        self.kid = IncomeSource.objects.create(name='Child', parent=self.root)
        for origin, amt in (('sales', D('15000')), ('purchase', D('-10000'))):
            CashSourceShare.objects.create(source=self.kid, origin=origin, amount=amt)
            CashSourceTotal.objects.create(source=self.kid, origin=origin, amount=amt)
        CashSourceShare.objects.create(source=None, origin='marker', amount=0)          # snapshot ban chuka
        ParentDue.objects.create(source=self.kid, kind='use', amount=D('10000'))        # purani memo
        ParentDue.objects.create(source=self.kid, kind='repay', amount=D('10000'))      # purani memo

    def main(self):
        return CashBalance.objects.get(id=1).balance

    def pocket(self):
        r = SourceCash.objects.filter(source=self.kid).first()
        return r.balance if r else D('0')

    def test_check_changes_nothing(self):
        out = StringIO()
        call_command('move_child_cash_to_pockets', '--check', stdout=out)
        self.assertEqual(self.main(), D('105000'))
        self.assertEqual(self.pocket(), D('0'))
        self.assertFalse(mig.already_applied())
        self.assertIn('Child', out.getvalue())

    def test_apply_moves_child_share_and_keeps_total(self):
        before = self.main() + source_cash.total_pockets()
        plan = mig.apply_plan()
        self.assertEqual(plan['total_moved'], D('5000'))
        self.assertEqual(self.main(), D('100000'))
        self.assertEqual(self.pocket(), D('5000'))
        self.assertEqual(self.main() + source_cash.total_pockets(), before)               # paisa-paisa barabar
        txn = CashTransaction.objects.get(transaction_type='transfer')
        self.assertEqual(txn.credit, D('5000'))
        self.assertIn('Child cash alag kiya', txn.description)
        row = SourceCashTransaction.objects.get(source=self.kid, origin='opening')
        self.assertEqual((row.direction, row.amount, row.cash_txn_id), ('in', D('5000'), txn.id))
        self.assertFalse(CashSourceShare.objects.filter(source=self.kid).exists())        # purane hissay hat gaye
        self.assertFalse(CashSourceTotal.objects.filter(source=self.kid).exists())
        self.assertTrue(mig.already_applied())

    def test_second_apply_does_nothing_twice(self):
        mig.apply_plan()
        with self.assertRaises(ValueError):
            mig.apply_plan()
        out = StringIO()
        call_command('move_child_cash_to_pockets', '--apply', stdout=out)                 # chup chap 'pehle ho chuki'
        self.assertEqual(self.main(), D('100000'))
        self.assertEqual(self.pocket(), D('5000'))

    def test_negative_share_gives_zero_pocket(self):
        ParentDue.objects.create(source=self.kid, kind='repay', amount=D('7000'))         # hissa 5,000 - 7,000 = -2,000
        plan = mig.apply_plan()
        self.assertEqual(plan['negatives'], {self.kid.id: D('-2000')})
        self.assertEqual(self.pocket(), D('0'))
        self.assertEqual(self.main(), D('105000'))                                         # main nahi badla

    def test_new_style_memo_rows_after_cutoff_are_ignored(self):
        # naye tareeqe ki 'Parent ke paise se' memo row (paisa seedha main se kata) child ka hissa nahi banati
        due = ParentDue.objects.create(source=self.kid, kind='use', amount=D('3000'))
        cutoff = datetime(2000, 1, 1)
        ParentDue.objects.filter(pk__in=ParentDue.objects.exclude(pk=due.pk).values('pk')).update(
            created_at=datetime(1999, 1, 1))
        plan = mig.apply_plan(cutoff=cutoff)
        self.assertEqual(plan['moves'], {self.kid.id: D('5000')})                          # 3,000 shamil nahi

    def test_refuses_without_snapshot(self):
        CashSourceShare.objects.filter(origin='marker').delete()
        with self.assertRaises(ValueError):
            mig.apply_plan()
        self.assertEqual(self.main(), D('105000'))

    def test_rollback_when_main_would_go_negative(self):
        CashBalance.objects.filter(id=1).update(balance=D('1000'))
        with self.assertRaises(ValueError):
            mig.apply_plan()
        self.assertEqual(self.main(), D('1000'))
        self.assertEqual(self.pocket(), D('0'))
        self.assertFalse(mig.already_applied())

    def test_force_backfill_after_move_keeps_marker_and_skips_children(self):
        from app.utils.income_cash_split import backfill_shares
        mig.apply_plan()
        backfill_shares(force=True)
        self.assertTrue(mig.already_applied())
        self.assertFalse(CashSourceShare.objects.filter(source=self.kid).exists())
