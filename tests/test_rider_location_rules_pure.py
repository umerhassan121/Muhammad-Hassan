"""Rider location ke pure rules ke tests (Django nahi chahiye).

Run from the project root:  python -I tests/test_rider_location_rules_pure.py
"""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location('rlr', os.path.join(ROOT, 'app/customer/rider_location_rules.py'))
r = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r)


class Problems(unittest.TestCase):
    def test_ok(self):
        self.assertIsNone(r.point_problem(30.3, 71.9, 20))
        self.assertIsNone(r.point_problem(30.3, 71.9, None))

    def test_bad(self):
        self.assertEqual(r.point_problem(None, 71.9), 'bad_coords')
        self.assertEqual(r.point_problem(91, 10), 'bad_coords')
        self.assertEqual(r.point_problem(10, 181), 'bad_coords')
        self.assertEqual(r.point_problem(0, 0), 'null_island')
        self.assertEqual(r.point_problem(30.3, 71.9, 151), 'low_accuracy')
        self.assertIsNone(r.point_problem(30.3, 71.9, 150))


class Motion(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(r.clean_motion(-1, 5), (None, 5.0))
        self.assertEqual(r.clean_motion(370, 0), (10.0, 0.0))
        self.assertEqual(r.clean_motion(float('nan'), float('inf')), (None, None))
        self.assertEqual(r.clean_motion('abc', -3), (None, None))
        self.assertEqual(r.clean_motion(None, None), (None, None))


class Jump(unittest.TestCase):
    def test_distance(self):
        d = r.haversine_m(30.0, 71.0, 30.0, 71.01)
        self.assertTrue(950 < d < 1000)

    def test_jump(self):
        self.assertFalse(r.is_jump(200, 1))            # chhota fasla
        self.assertFalse(r.is_jump(500, 20))           # 25 m/s - mumkin
        self.assertTrue(r.is_jump(5000, 10))           # 500 m/s - namumkin
        self.assertTrue(r.is_jump(400, 0))             # dt 0 -> 1 second maana jata hai

    def test_late(self):
        self.assertFalse(r.is_late(100, 120))
        self.assertTrue(r.is_late(100, 131))


if __name__ == '__main__':
    unittest.main()
