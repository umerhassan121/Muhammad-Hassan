"""Wholesale Step 8: due date / overdue / statement ke pure qaide.

Run from the project root:  python -I tests/test_due_rules_pure.py
"""
import importlib.util
import os
import unittest
from datetime import date, datetime
from decimal import Decimal as D

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location('due_rules', os.path.join(ROOT, 'app/utils/due_rules.py'))
dr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dr)


class DueDate(unittest.TestCase):
    def test_credit_days_15(self):
        self.assertEqual(dr.due_date_for(date(2026, 12, 1), 15), date(2026, 12, 16))

    def test_month_end_rollover(self):
        self.assertEqual(dr.due_date_for(date(2026, 12, 20), 15), date(2027, 1, 4))

    def test_datetime_input(self):
        self.assertEqual(dr.due_date_for(datetime(2026, 12, 1, 23, 30), 15), date(2026, 12, 16))

    def test_zero_or_empty_days_is_none(self):
        for v in (0, None, '', '0', -5, 'abc'):
            self.assertIsNone(dr.due_date_for(date(2026, 12, 1), v))


class Late(unittest.TestCase):
    def test_days_late(self):
        self.assertEqual(dr.days_late(date(2026, 12, 1), date(2026, 12, 7)), 6)

    def test_due_today_or_future_not_late(self):
        self.assertEqual(dr.days_late(date(2026, 12, 7), date(2026, 12, 7)), 0)
        self.assertEqual(dr.days_late(date(2026, 12, 9), date(2026, 12, 7)), 0)

    def test_no_due_date_never_late(self):
        self.assertEqual(dr.days_late(None, date(2026, 12, 7)), 0)

    def test_is_overdue_needs_balance(self):
        self.assertTrue(dr.is_overdue(date(2026, 12, 1), D('10'), date(2026, 12, 7)))
        self.assertFalse(dr.is_overdue(date(2026, 12, 1), D('0'), date(2026, 12, 7)))


class AdvanceSplit(unittest.TestCase):
    def test_no_payments_all_paid_is_advance(self):
        out = dr.split_paid_at_billing([(1, D('1000')), (2, D('0'))], {}, D('0'))
        self.assertEqual(out, {1: D('1000.00'), 2: D('0.00')})

    def test_direct_payment_is_not_advance(self):
        out = dr.split_paid_at_billing([(1, D('1500'))], {1: D('500')}, D('0'))
        self.assertEqual(out[1], D('1000.00'))

    def test_unattributed_fills_oldest_first(self):
        # invoice 1: advance 1000 + FIFO 3000 = paid 4000; invoice 2 : FIFO 500 = paid 500
        out = dr.split_paid_at_billing([(1, D('4000')), (2, D('500'))], {}, D('3500'))
        self.assertEqual(out[1] + out[2], D('1000.00'))   # kul advance sahi

    def test_total_credit_always_equals_paid_minus_payments(self):
        sales = [(1, D('700')), (2, D('300')), (3, D('50'))]
        out = dr.split_paid_at_billing(sales, {2: D('100')}, D('400'))
        self.assertEqual(sum(out.values()), D('1050') - D('100') - D('400'))


class Statement(unittest.TestCase):
    EVENTS = [
        {'date': date(2026, 11, 1), 'order': 0, 'kind': 'invoice', 'ref': 'A', 'debit': D('1000'), 'credit': 0},
        {'date': date(2026, 11, 10), 'order': 2, 'kind': 'payment', 'ref': '', 'debit': 0, 'credit': D('400')},
        {'date': date(2026, 12, 1), 'order': 0, 'kind': 'invoice', 'ref': 'B', 'debit': D('500'), 'credit': 0},
        {'date': date(2026, 12, 1), 'order': 1, 'kind': 'advance', 'ref': 'B', 'debit': 0, 'credit': D('100')},
    ]

    def test_full_range_running_balance(self):
        r = dr.build_statement_lines(self.EVENTS)
        self.assertEqual(r['opening'], 0)
        self.assertEqual([l['balance'] for l in r['lines']], [D('1000'), D('600'), D('1100'), D('1000')])
        self.assertEqual(r['closing'], D('1000'))

    def test_opening_balance_for_date_from(self):
        r = dr.build_statement_lines(self.EVENTS, date_from=date(2026, 12, 1))
        self.assertEqual(r['opening'], D('600'))
        self.assertEqual(len(r['lines']), 2)
        self.assertEqual(r['lines'][0]['balance'], D('1100'))
        self.assertEqual(r['closing'], D('1000'))

    def test_date_to_cuts_later_entries(self):
        r = dr.build_statement_lines(self.EVENTS, date_to=date(2026, 11, 30))
        self.assertEqual(r['closing'], D('600'))
        self.assertEqual(r['total_debit'], D('1000'))
        self.assertEqual(r['total_credit'], D('400'))

    def test_same_day_order_invoice_before_advance(self):
        r = dr.build_statement_lines(self.EVENTS, date_from=date(2026, 12, 1))
        self.assertEqual([l['kind'] for l in r['lines']], ['invoice', 'advance'])

    def test_empty(self):
        r = dr.build_statement_lines([])
        self.assertEqual((r['opening'], r['closing'], r['lines']), (0, 0, []))


if __name__ == '__main__':
    unittest.main()
