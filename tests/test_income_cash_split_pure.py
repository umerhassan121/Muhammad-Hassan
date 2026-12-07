import importlib.util
from decimal import Decimal as D

spec = importlib.util.spec_from_file_location(
    'ics', __file__.replace('tests/test_income_cash_split_pure.py', 'app/utils/income_cash_split.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

# parent 1 (kids 2, 3), parent 4 alone. Main cash 100,000
parents = {1: None, 2: 1, 3: 1, 4: None}
# parent gave child 2 Rs 10,000 (parent -10,000, child +10,000), child bought maal (-10,000), sold for 15,000 (+15,000)
own = {1: D('-10000'), 2: D('15000'), 4: D('5000')}
r = m.build_split(D('100000'), own, parents)
assert r['own'][2] == 15000 and r['own'][3] == 0                   # missing source = 0
assert r['total'][1] == D('5000')                                  # -10,000 + 15,000 + 0
assert r['total'][4] == 5000 and r['total'][2] == 15000
assert r['attributed'] == D('10000') and r['common'] == D('90000')
assert r['common'] + r['attributed'] == r['main'] == 100000        # hamesha main cash ke barabar

# child repays 10,000 to parent: child -10,000, parent +10,000 -> parent total unchanged, split moves
own2 = {1: D('0'), 2: D('5000'), 4: D('5000')}
r2 = m.build_split(D('100000'), own2, parents)
assert r2['total'][1] == 5000 and r2['own'][1] == 0 and r2['common'] == 90000   # total cash same, nothing double counted

# deep tree + cycle safety
r3 = m.build_split(D('0'), {3: D('7')}, {1: None, 2: 1, 3: 2})
assert r3['total'][1] == 7 and r3['total'][2] == 7 and r3['total'][3] == 7
r4 = m.build_split(D('0'), {1: D('1'), 2: D('2')}, {1: 2, 2: 1})   # bad cycle must not hang
assert r4['attributed'] == 3
# no main cash row at all
assert m.build_split(None, {}, {})['common'] == 0
print('OK')

# ---- Step 7: root_only - cash_split ab sirf root sources + Common ka batwara deta hai
import importlib.util as _u
_sp = _u.spec_from_file_location('ics7', __file__.replace('tests/test_income_cash_split_pure.py', 'app/utils/income_cash_split.py'))
_m7 = _u.module_from_spec(_sp); _sp.loader.exec_module(_m7)
from decimal import Decimal as _D
_own = {1: _D('500'), 2: _D('300'), 3: _D('200')}
_par = {1: None, 2: 1, 3: 2}                                   # 1 root, 2 child, 3 grandchild
assert _m7.root_only(_own, _par) == {1: _D('500')}
assert _m7.root_only({1: _D('5'), 9: _D('1')}, {1: None}) == {1: _D('5'), 9: _D('1')}   # anjaan id chhodi nahi jati
_r = _m7.build_split(_D('1000'), _m7.root_only(_own, _par), _par)
assert _r['common'] == _D('500') and _r['attributed'] == _D('500') and _r['total'][1] == _D('500')
print('root_only ok')
