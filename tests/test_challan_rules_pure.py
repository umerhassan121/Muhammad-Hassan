"""Wholesale Step 6: challan ke pure tests (Django nahi chahiye).

Run from the project root:  python -I tests/test_challan_rules_pure.py
"""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location('challan_rules', os.path.join(ROOT, 'app/utils/challan_rules.py'))
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)


class PendingByProduct(unittest.TestCase):
    def test_nothing_delivered(self):
        self.assertEqual(cr.pending_by_product({1: 100}, {}), {1: 100})

    def test_partial_and_full(self):
        self.assertEqual(cr.pending_by_product({1: 100, 2: 5}, {1: 60, 2: 5}), {1: 40})

    def test_float_noise_is_not_pending(self):
        self.assertEqual(cr.pending_by_product({1: 0.3}, {1: 0.1 + 0.2}), {})


class ParseRequested(unittest.TestCase):
    pending = {1: 100, 2: 40}
    names = {1: 'Urea', 2: 'DAP'}

    def test_valid_partial(self):
        qtys, errs = cr.parse_requested({1: '60', 2: ''}, self.pending, self.names)
        self.assertEqual(qtys, {1: 60.0})
        self.assertEqual(errs, [])

    def test_more_than_pending_is_error(self):
        qtys, errs = cr.parse_requested({1: '60', 2: '50'}, self.pending, self.names)
        self.assertEqual(len(errs), 1)
        self.assertIn('DAP', errs[0])
        self.assertIn('40', errs[0])

    def test_exact_pending_ok(self):
        qtys, errs = cr.parse_requested({1: '100'}, self.pending, self.names)
        self.assertEqual((qtys, errs), ({1: 100.0}, []))

    def test_bad_numbers(self):
        for bad in ('abc', 'nan', 'inf', '-5'):
            qtys, errs = cr.parse_requested({1: bad}, self.pending, self.names)
            self.assertTrue(errs, bad)
            self.assertEqual(qtys, {})

    def test_all_zero_or_missing_is_error(self):
        _, errs = cr.parse_requested({1: '0', 2: '0'}, self.pending, self.names)
        self.assertEqual(len(errs), 1)
        _, errs = cr.parse_requested({}, self.pending, self.names)
        self.assertEqual(len(errs), 1)

    def test_unknown_product_ignored(self):
        qtys, errs = cr.parse_requested({1: '5', 99: '7'}, self.pending, self.names)
        self.assertEqual(qtys, {1: 5.0})


class AllocateLines(unittest.TestCase):
    def test_single_line_two_challans(self):
        lines = [(10, 1, 100, 'p')]
        first = cr.allocate_lines(lines, {}, {1: 60})
        self.assertEqual(first, [(10, 1, 60, 'p', 100, 40)])
        second = cr.allocate_lines(lines, {1: 60}, {1: 40})
        self.assertEqual(second, [(10, 1, 40, 'p', 100, 0)])

    def test_same_product_on_two_lines(self):
        lines = [(10, 1, 50, 'a'), (11, 1, 50, 'b')]
        out = cr.allocate_lines(lines, {1: 30}, {1: 40})     # 30 pehle ja chuka, ab 40
        self.assertEqual(out, [(10, 1, 20, 'a', 50, 0), (11, 1, 20, 'b', 50, 30)])
        self.assertEqual(sum(o[2] for o in out), 40)

    def test_unrequested_product_skipped(self):
        lines = [(10, 1, 5, 'a'), (11, 2, 5, 'b')]
        out = cr.allocate_lines(lines, {}, {2: 3})
        self.assertEqual(out, [(11, 2, 3, 'b', 5, 2)])


class PendingAfterEach(unittest.TestCase):
    def test_running_pending(self):
        self.assertEqual(cr.pending_after_each(100, [60, 40]), [40, 0])

    def test_never_negative(self):
        self.assertEqual(cr.pending_after_each(10, [15]), [0])


class SummaryText(unittest.TestCase):
    def test_text(self):
        self.assertEqual(cr.summary_text([('Urea', 60), ('DAP', 2.5)]), 'Urea x 60, DAP x 2.5')


if __name__ == '__main__':
    unittest.main()
