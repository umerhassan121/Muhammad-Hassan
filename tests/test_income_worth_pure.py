"""Income Sources Step 5 - Kul Sampatti formula helper (pure, Django ke baghair)."""
import importlib.util
from decimal import Decimal as D

ROOT = __file__.replace('tests/test_income_worth_pure.py', '')
spec = importlib.util.spec_from_file_location('iw_', ROOT + 'app/utils/income_worth.py')
iw = importlib.util.module_from_spec(spec); spec.loader.exec_module(iw)

w = iw.worth(D('100'), D('50'), D('30'), D('20'))
assert w == {'cash': D('100'), 'stock': D('50'), 'lena': D('30'), 'dena': D('20'), 'net': D('160')}
assert iw.worth(None, None, None, D('5'))['net'] == D('-5')          # None counts as 0
assert iw.worth(D('0'), D('0'), D('0'), D('0'))['net'] == D('0')
assert iw.worth(D('10.10'), D('0.20'), D('0'), D('0.30'))['net'] == D('10.00')

assert iw.cash_difference(None, D('100')) is None
assert iw.cash_difference(D('120'), D('100')) == D('20')
assert iw.cash_difference('80.5', D('100')) == D('-19.5')
assert iw.cash_difference(D('7'), None) == D('7')

# the page text names every part of the formula
for label in ('Cash', 'Stock', 'Lena', 'Dena'):
    assert label in iw.FORMULA and label in [p[0] for p in iw.PARTS]
print('income_worth pure tests OK')
