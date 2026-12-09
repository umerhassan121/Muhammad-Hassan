"""Salesman Step 5: auto-approve ka faisla (pure, Django nahi chahiye).

Run from the project root:  python -I tests/test_salesman_auto_approve_pure.py
"""
import importlib.util
import os
import unittest
from decimal import Decimal as D

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location('aa', os.path.join(ROOT, 'app/utils/salesman_auto_approve.py'))
aa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(aa)


class Qualifies(unittest.TestCase):
    def test_off_never_qualifies(self):
        self.assertFalse(aa.qualifies(False, 100000, 10))

    def test_under_limit(self):
        self.assertTrue(aa.qualifies(True, 1000, 900))

    def test_equal_to_limit_is_allowed(self):
        self.assertTrue(aa.qualifies(True, '1000', D('1000.00')))

    def test_over_limit(self):
        self.assertFalse(aa.qualifies(True, 1000, D('1000.01')))

    def test_zero_or_bad_limit_means_nothing_qualifies(self):
        self.assertFalse(aa.qualifies(True, 0, 10))
        self.assertFalse(aa.qualifies(True, '', 10))
        self.assertFalse(aa.qualifies(True, 'abc', 10))
        self.assertFalse(aa.qualifies(True, None, 10))

    def test_empty_order_never_qualifies(self):
        self.assertFalse(aa.qualifies(True, 1000, 0))


if __name__ == '__main__':
    unittest.main()
