"""Django test - child cash plan Step 9: page 1 ki poori misaal asli code (update_balance, child_pays_parent) se.

Copy to app/tests_child_cash_scenario.py aur chalao:  python manage.py test app.tests_child_cash_scenario
NOTE: Django install ke baghair likha gaya - field naam alag hon to setUp theek karo (assertions asal cheez hain).
"""
from decimal import Decimal as D

from django.core.exceptions import ValidationError
from django.test import TestCase

from app.models import CashBalance, IncomeSource, ParentDue, SourceCash
from app.utils import source_cash


class ChildCashScenarioTest(TestCase):
    def setUp(self):
        CashBalance.update_balance(D('100000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Parent')
        self.kid = IncomeSource.objects.create(name='Child', parent=self.root)

    def main(self):
        return CashBalance.objects.get(id=1).balance

    def pocket(self):
        r = SourceCash.objects.filter(source=self.kid).first()
        return r.balance if r else D('0')

    def due(self):
        from django.db.models import Sum
        use = ParentDue.objects.filter(source=self.kid, kind='use').aggregate(t=Sum('amount'))['t'] or D('0')
        rep = ParentDue.objects.filter(source=self.kid, kind='repay').aggregate(t=Sum('amount'))['t'] or D('0')
        return use - rep

    def test_page1_example(self):
        # 1) child 10,000 ka maal 'Parent ke paise se' (cash bina source: main se kate) + ParentDue use
        CashBalance.update_balance(D('10000'), 'purchase')
        ParentDue.objects.create(source=self.kid, kind='use', amount=D('10000'))
        self.assertEqual((self.main(), self.pocket(), self.due()), (D('90000'), D('0'), D('10000')))
        # 2) 15,000 ki cash sale - poori child ki
        CashBalance.update_balance(D('15000'), 'sale', shares={self.kid.id: D('15000')}, origin='sales')
        self.assertEqual((self.main(), self.pocket()), (D('90000'), D('15000')))
        # 3) wapsi: lagat 10,000 child ke cash se main cash mein
        source_cash.child_pays_parent(self.kid, D('10000'), None, 'wapsi')
        ParentDue.objects.create(source=self.kid, kind='repay', amount=D('10000'), cash_moved=True)
        self.assertEqual((self.main(), self.pocket(), self.due()), (D('100000'), D('5000'), D('0')))
        self.assertEqual(self.main() + source_cash.total_pockets(), D('105000'))

    def test_overspend_rolls_back(self):
        CashBalance.update_balance(D('500'), 'sale', shares={self.kid.id: D('500')}, origin='sales')
        with self.assertRaises(ValidationError):
            CashBalance.update_balance(D('600'), 'purchase', shares={self.kid.id: D('600')}, origin='purchase')
        self.assertEqual((self.main(), self.pocket()), (D('100000'), D('500')))

    def test_repay_more_than_pocket_refused(self):
        CashBalance.update_balance(D('3000'), 'sale', shares={self.kid.id: D('3000')}, origin='sales')
        with self.assertRaises(ValidationError):
            source_cash.child_pays_parent(self.kid, D('5000'), None, 'wapsi')
        self.assertEqual((self.main(), self.pocket()), (D('100000'), D('3000')))

    def test_grandchild_repays_into_parent_pocket(self):
        grand = IncomeSource.objects.create(name='Grandchild', parent=self.kid)
        CashBalance.update_balance(D('2000'), 'sale', shares={grand.id: D('2000')}, origin='sales')
        source_cash.child_pays_parent(grand, D('1500'), None, 'wapsi')
        self.assertEqual(self.main(), D('100000'))                  # D3: main nahi, parent child ke pocket mein
        self.assertEqual(self.pocket(), D('1500'))
        self.assertEqual(source_cash.pocket_balance(grand.id), D('500'))
