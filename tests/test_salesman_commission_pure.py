import importlib.util, os
from datetime import date
from decimal import Decimal as D

path = os.path.join(os.path.dirname(__file__), '..', 'app', 'utils', 'commission_rules.py')
spec = importlib.util.spec_from_file_location('cr', path)
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)

d = date(2026, 12, 1)
assert cr.summarize([(d, 100000, 2), (d, -10000, 2)]) == (D('1800.00'), [('2026-12', D('1800.00'))])
rules = [(None, d, 1, D('2'), 'invoice'), (7, d, 2, D('3'), 'payment')]
assert cr.pick_rule(rules, 7, d)[3] == 3
assert cr.pick_rule(rules, 8, d)[3] == 2
assert cr.pick_rule(rules, 8, date(2026, 11, 30)) is None
print('OK')
