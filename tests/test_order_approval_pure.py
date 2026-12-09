"""Wholesale approval ke pure tests (Django nahi chahiye).

Run from the project root:  python -I tests/test_order_approval_pure.py
"""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location('order_approval', os.path.join(ROOT, 'app/utils/order_approval.py'))
oa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(oa)


class FindShortage(unittest.TestCase):
    def test_enough_stock(self):
        self.assertIsNone(oa.find_shortage({1: 10, 2: 5}, {1: 10, 2: 50}))

    def test_short_reports_name_and_numbers(self):
        msg = oa.find_shortage({1: 10, 2: 5}, {1: 10, 2: 3}, {2: 'DAP'})
        self.assertIn('DAP', msg)
        self.assertIn('5', msg)
        self.assertIn('3', msg)

    def test_missing_inventory_counts_as_zero(self):
        self.assertIn('#9', oa.find_shortage({9: 1}, {}))

    def test_negative_available_shown_as_zero(self):
        self.assertIn('available 0', oa.find_shortage({1: 2}, {1: -4}))

    def test_exact_qty_ok(self):
        self.assertIsNone(oa.find_shortage({1: 2.5}, {1: 2.5}))


if __name__ == '__main__':
    unittest.main()
