"""Income Sources milan (Step 1) - pure helpers, Django ke baghair."""
import importlib.util
from datetime import date
from decimal import Decimal as D

ROOT = __file__.replace('tests/test_income_reconcile_pure.py', '')
spec = importlib.util.spec_from_file_location('rc_', ROOT + 'app/utils/income_reconcile.py')
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)

# ---- compare
assert rc.compare(D('100'), D('100')) == (D('0'), True)
assert rc.compare(D('100'), D('100.005'))[1] is True
assert rc.compare(D('100'), D('90')) == (D('-10'), False)

# ---- rollup_gaps: 1 parent, 2 children
cm = {None: [1], 1: [2, 3]}
own = {1: (D('10'), D('1')), 2: (D('20'), D('2')), 3: (D('30'), D('3'))}
good = {1: (D('60'), D('6')), 2: (D('20'), D('2')), 3: (D('30'), D('3'))}
assert rc.rollup_gaps(cm, own, good) == []
bad = dict(good); bad[1] = (D('55'), D('6'))
gaps = rc.rollup_gaps(cm, own, bad)
assert [g[0] for g in gaps] == [1] and gaps[0][1] == D('60') and gaps[0][3] == D('55')

# ---- find_overlaps
def src(i, name, lt, wh=None, cats=()):
    return {'id': i, 'name': name, 'link_type': lt, 'warehouse_id': wh, 'cats': list(cats)}

assert rc.find_overlaps([src(1, 'A', 'manual'), src(2, 'B', 'manual')]) == []
assert rc.find_overlaps([src(1, 'A', 'sales', 5), src(2, 'B', 'sales', 6)]) == []
dup = rc.find_overlaps([src(1, 'A', 'sales', 5), src(2, 'B', 'sales', 5)])
assert len(dup) == 1 and dup[0][1] == ['A', 'B']
allw = rc.find_overlaps([src(1, 'A', 'sales', None), src(2, 'B', 'sales', 6)])
assert len(allw) == 1
assert rc.find_overlaps([src(1, 'A', 'sales', None)]) == []                   # akela "sab sales" theek hai
mix = rc.find_overlaps([src(1, 'A', 'sales', 5), src(2, 'B', 'category', cats=[1])])
assert len(mix) == 1
cat = rc.find_overlaps([src(1, 'A', 'category', cats=[1, 2]), src(2, 'B', 'category', cats=[2, 3])])
assert len(cat) == 1 and cat[0][1] == ['A', 'B']
assert rc.find_overlaps([src(1, 'A', 'category', cats=[1]), src(2, 'B', 'category', cats=[2])]) == []

# ---- stale_manual
today = date(2026, 12, 3)
last = {1: date(2026, 12, 3), 2: date(2026, 12, 1), 3: date(2026, 11, 20)}
st = rc.stale_manual([(1, 'A'), (2, 'B'), (3, 'C'), (4, 'D')], last, today, 3)
assert [x[0] for x in st] == [3, 4]
assert st[0][3] == 13 and st[1][2] is None and st[1][3] is None
# ---- pending_today
assert rc.pending_today([(1, 'A'), (2, 'B'), (3, 'C')], {2}) == [{'id': 1, 'name': 'A'}, {'id': 3, 'name': 'C'}]
assert rc.pending_today([(1, 'A')], {1}) == [] and rc.pending_today([], set()) == []
print('income_reconcile pure tests OK')

# ---- folder_ids (manual parent that only holds children is not asked for entries)
cm = {None: [1], 1: [2, 3], 2: [4]}
assert rc.folder_ids([1, 2, 3], cm, set(), [1, 2, 3, 4]) == {1, 2}           # 3 has no child -> real manual
assert rc.folder_ids([1, 2, 3], cm, {1}, [1, 2, 3, 4]) == {2}                # 1 has own entries -> checked
assert rc.folder_ids([2], cm, set(), [1, 2, 3]) == set()                     # its only child is inactive
assert rc.folder_ids([], cm, set(), []) == set()
print('folder_ids tests OK')
