"""Credit limit ke tests jo Django nahi chahte.

Run from the project root:  python -I tests/test_credit_pure.py
"""
import importlib.util
import os
import unittest
from decimal import Decimal as D
from types import SimpleNamespace as NS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location('credit', os.path.join(ROOT, 'app/utils/credit.py'))
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)


class Evaluate(unittest.TestCase):
    def test_zero_limit_always_ok(self):
        self.assertEqual(cr.evaluate_credit(0, 999999, 999999), (True, ''))
        self.assertEqual(cr.evaluate_credit(D('0.00'), 5, 5), (True, ''))

    def test_within_limit_ok(self):
        self.assertTrue(cr.evaluate_credit(50000, 20000, 30000)[0])   # barabar = ok
        self.assertTrue(cr.evaluate_credit(50000, 0, 100)[0])

    def test_over_limit_blocked_with_message(self):
        ok, msg = cr.evaluate_credit(50000, 40000, 15000)
        self.assertFalse(ok)
        self.assertIn('50,000.00', msg)    # limit
        self.assertIn('40,000.00', msg)    # use
        self.assertIn('15,000.00', msg)    # is order ki raqam
        self.assertIn('5,000.00', msg)     # kitna zyada

    def test_already_over_blocks_any_new_amount(self):
        self.assertFalse(cr.evaluate_credit(1000, 1200, 1)[0])

    def test_zero_new_amount_when_already_over(self):
        self.assertFalse(cr.evaluate_credit(1000, 1200, 0)[0])


class CheckCredit(unittest.TestCase):
    def cust(self, limit, used):
        return NS(credit_limit=D(str(limit)), credit_used=lambda: D(str(used)))

    def test_none_customer(self):
        self.assertEqual(cr.check_credit(None, 100), (True, ''))

    def test_no_limit_customer_never_calls_credit_used(self):
        def boom():
            raise AssertionError('credit_used nahi bulana chahiye')
        c = NS(credit_limit=D('0.00'), credit_used=boom)
        self.assertEqual(cr.check_credit(c, 10 ** 9), (True, ''))

    def test_limit_customer(self):
        self.assertTrue(cr.check_credit(self.cust(50000, 10000), 40000)[0])
        self.assertFalse(cr.check_credit(self.cust(50000, 10000), 40000.01)[0])


if __name__ == '__main__':
    unittest.main()
