"""Step 9: app/urls/ package theek juda hai (Django nahi chahiye).

Run from the project root:  python -I tests/test_urls_package_pure.py
"""
import ast
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'app', 'urls')


def _parts():
    return sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(PKG, '*.py'))
                  if not p.endswith('__init__.py'))


class UrlsPackage(unittest.TestCase):
    def test_old_single_file_is_gone(self):
        # app/urls.py aur app/urls/ saath nahi hone chahiye (package jeet jata hai, file bekar rehti hai)
        self.assertFalse(os.path.exists(os.path.join(ROOT, 'app', 'urls.py')))

    def test_init_joins_every_part_exactly_once_in_order(self):
        src = open(os.path.join(PKG, '__init__.py'), encoding='utf-8').read()
        listed = re.findall(r'^    (\w+),$', src.split('for _module in (')[1].split('\n):')[0], re.M)
        self.assertEqual(sorted(listed), _parts())
        self.assertEqual(len(listed), len(set(listed)))

    def test_each_part_has_urlpatterns_and_binds_its_names(self):
        import builtins
        for name in _parts():
            tree = ast.parse(open(os.path.join(PKG, name + '.py'), encoding='utf-8').read())
            bound = {a.asname or a.name.split('.')[0] for n in tree.body
                     if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
            assigns = [n for n in tree.body if isinstance(n, ast.Assign)
                       and n.targets[0].id == 'urlpatterns']
            self.assertEqual(len(assigns), 1, name)
            used = {n.id for n in ast.walk(assigns[0]) if isinstance(n, ast.Name)}
            missing = [u for u in used if u not in bound and u != 'urlpatterns' and not hasattr(builtins, u)]
            self.assertEqual(missing, [], name)

    def test_api_routes_stay_last(self):
        src = open(os.path.join(PKG, '__init__.py'), encoding='utf-8').read()
        self.assertTrue(src.rstrip().endswith("path('', include('app.urls_api')),\n]"))


if __name__ == '__main__':
    unittest.main()
