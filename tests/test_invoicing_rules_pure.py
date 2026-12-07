"""Wholesale Step 7: partial invoice ke pure tests (Django nahi chahiye).

Run from the project root:  python -I tests/test_invoicing_rules_pure.py
"""
import importlib.util
import os
import unittest
from decimal import Decimal as D

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location('invoicing_rules', os.path.join(ROOT, 'app/utils/invoicing_rules.py'))
ir = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ir)


class BillNo(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(ir.invoice_bill_no('ORD-1', 0), 'INV-ORD-1-1')
        self.assertEqual(ir.invoice_bill_no('ORD-1', 2), 'INV-ORD-1-3')


class Advance(unittest.TestCase):
    def test_only_first_invoice_gets_advance(self):
        first = ir.advance_for_invoice(D('1000'), D('0'), D('5100'))
        second = ir.advance_for_invoice(D('1000'), first, D('3400'))
        self.assertEqual((first, second), (D('1000.00'), D('0.00')))

    def test_advance_bigger_than_first_invoice_spills_over(self):
        first = ir.advance_for_invoice(D('5000'), D('0'), D('3000'))
        second = ir.advance_for_invoice(D('5000'), first, D('4000'))
        self.assertEqual((first, second), (D('3000.00'), D('2000.00')))
        self.assertEqual(first + second, D('5000.00'))

    def test_no_advance(self):
        self.assertEqual(ir.advance_for_invoice(0, 0, D('100')), D('0.00'))


class Discount(unittest.TestCase):
    def test_split_adds_up_to_order_discount(self):
        first = ir.discount_for_invoice(D('100'), D('1000'), D('600'), D('0'), False)
        last = ir.discount_for_invoice(D('100'), D('1000'), D('400'), first, True)
        self.assertEqual(first, D('60.00'))
        self.assertEqual(first + last, D('100.00'))

    def test_no_discount(self):
        self.assertEqual(ir.discount_for_invoice(0, D('1000'), D('600'), 0, False), D('0.00'))

    def test_rounding_remainder_goes_to_last(self):
        a = ir.discount_for_invoice(D('10'), D('300'), D('100'), D('0'), False)
        b = ir.discount_for_invoice(D('10'), D('300'), D('100'), a, False)
        c = ir.discount_for_invoice(D('10'), D('300'), D('100'), a + b, True)
        self.assertEqual(a + b + c, D('10.00'))


class FullyInvoiced(unittest.TestCase):
    def test_partial_then_full(self):
        self.assertFalse(ir.fully_invoiced({1: 100}, {1: 60}))
        self.assertTrue(ir.fully_invoiced({1: 100}, {1: 100}))

    def test_every_product_needed(self):
        self.assertFalse(ir.fully_invoiced({1: 5, 2: 5}, {1: 5}))

    def test_empty_order_is_not_invoiced(self):
        self.assertFalse(ir.fully_invoiced({}, {}))


class ReservedRelease(unittest.TestCase):
    def test_only_invoiced_qty(self):
        self.assertEqual(ir.reserved_release(100, 0, 60), 60)
        self.assertEqual(ir.reserved_release(100, 60, 40), 40)

    def test_never_more_than_reserved(self):
        self.assertEqual(ir.reserved_release(100, 90, 40), 10)
        self.assertEqual(ir.reserved_release(0, 0, 40), 0)


if __name__ == '__main__':
    unittest.main()
