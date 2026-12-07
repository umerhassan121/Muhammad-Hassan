"""Purchase screen ke source-cash helper ka pure test (Django ke baghair)."""
import importlib.util

ROOT = __file__.replace('tests/test_purchase_source_cash_pure.py', '')
spec = importlib.util.spec_from_file_location('psc_', ROOT + 'app/utils/purchase_source_cash.py')
psc = importlib.util.module_from_spec(spec); spec.loader.exec_module(psc)

from decimal import Decimal as D
d = psc.describe(7, 'Sabzi', True, 'Dukaan', D('0.00'))
assert d == {'found': True, 'source_id': 7, 'source': 'Sabzi', 'is_child': True, 'parent': 'Dukaan', 'cash': 0.0,
             'parent_id': None, 'parent_cash': 0.0}
d2 = psc.describe(7, 'Sabzi', True, 'Dukaan', D('10'), 1, D('2500.5'))
assert d2['parent_id'] == 1 and d2['parent_cash'] == 2500.5
r = psc.describe(1, 'Dukaan', False, None, D('1500.50'))
assert r['is_child'] is False and r['parent'] == '' and r['cash'] == 1500.5

pp = psc.parent_portions
assert pp([(1, D('10000'), True)], D('0')) == {1: D('10000')}                 # cash nahi: poora parent se
assert pp([(1, D('10000'), True)], D('6000')) == {1: D('4000')}               # sirf kami
assert pp([(1, D('10000'), True)], D('10000')) == {}                          # cash kafi: parent se kuch nahi
assert pp([(1, D('10000'), True)], D('25000')) == {}
assert pp([(1, D('5000'), False), (2, D('5000'), True)], D('7000')) == {2: D('3000')}   # untick wala pehle cash se
assert pp([(1, D('5000'), True), (2, D('5000'), True)], D('2000')) == {1: D('5000'), 2: D('3000')}
assert pp([(1, D('5000'), False), (2, D('1000'), True)], D('0')) == {2: D('1000')}      # tick se zyada nahi (baqi kami source ke zimme)
assert pp([(1, D('5000'), False)], D('0')) == {}                                        # tick nahi: kuch nahi
print('test_purchase_source_cash_pure OK')
