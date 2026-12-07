"""Step 8 (muntaqili) ka pure test - Django ke baghair."""
import importlib.util
from datetime import datetime, timezone
from decimal import Decimal as D

spec = importlib.util.spec_from_file_location(
    'ccm', __file__.replace('tests/test_child_cash_migration_pure.py', 'app/utils/child_cash_migration.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

# --- plan_moves: page 1 ki misaal (purana hisaab): Main 105,000, child ka hissa 5,000
parent_of = {1: None, 2: 1}
plan = m.plan_moves(D('105000'), {1: D('7000'), 2: D('5000')}, parent_of)
assert plan['moves'] == {2: D('5000.00')} and plan['negatives'] == {} and plan['ok']
assert plan['main_before'] == D('105000.00') and plan['main_after'] == D('100000.00')
assert m.totals_conserved(plan)                                  # root source (1) ka hissa main mein hi raha

# --- negative hissa (D6): pocket 0, main cash nahi badalta, alag list
parent_of = {1: None, 2: 1, 3: 1, 4: 2}                          # 4 = grandchild
plan = m.plan_moves(D('50000'), {2: D('-300'), 3: D('1200.5'), 4: D('0')}, parent_of)
assert plan['negatives'] == {2: D('-300.00')} and plan['moves'] == {3: D('1200.50')} and plan['zero'] == [4]
assert plan['pockets_after'] == {3: D('1200.50'), 2: D('0'), 4: D('0')}
assert plan['main_after'] == D('48799.50') and m.totals_conserved(plan)

# --- grandchild ka apna hissa alag (parent ka total nahi)
plan = m.plan_moves(D('10000'), {2: D('1000'), 4: D('400')}, parent_of)
assert plan['moves'] == {2: D('1000.00'), 4: D('400.00'), } and plan['total_moved'] == D('1400.00')

# --- main cash se zyada nikalna ho to rok do
plan = m.plan_moves(D('1000'), {2: D('800'), 3: D('500')}, parent_of)
assert not plan['ok'] and plan['main_after'] == D('-300.00') and 'Main Cash' in plan['problem']

# --- koi child nahi / sab zero
plan = m.plan_moves(D('777'), {}, {1: None})
assert plan['moves'] == {} and plan['main_after'] == D('777.00') and plan['ok'] and m.totals_conserved(plan)

# --- paisa-paisa: kai child, total hamesha barabar
import random
random.seed(8)
for _ in range(200):
    po = {i: (None if i == 0 else random.choice([None, 0, 1, 2])) for i in range(6)}
    own = {i: D(random.randint(-50000, 90000)) / 100 for i in range(6)}
    main = D(random.randint(0, 9000000)) / 100
    p = m.plan_moves(main, own, po)
    assert m.totals_conserved(p)
    if p['ok']:
        assert p['main_after'] >= 0

# --- ParentDue rows: purani memo / naye memo / asli transfer
cut = datetime(2026, 11, 20, 12, 0)
rows = [
    (1, 'use', D('10000'), False, datetime(2026, 11, 1)),                 # purani memo
    (2, 'repay', D('2000'), False, datetime(2026, 11, 10)),               # purani memo
    (3, 'use', D('500'), False, datetime(2026, 11, 25)),                  # cutoff ke baad: naye tareeqe ki memo
    (4, 'repay', D('300'), True, datetime(2026, 11, 26)),                 # asli transfer
    (5, 'use', D('50'), False, datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)),   # cutoff par (tz ke saath) -> naya
]
legacy, new_memo, real = m.classify_due_rows(rows, cut)
assert legacy == [1, 2] and new_memo == [3, 5] and real == [4]
legacy, new_memo, real = m.classify_due_rows(rows, None)                  # cutoff nahi: sab memo purani
assert legacy == [1, 2, 3, 5] and new_memo == [] and real == [4]

# --- earliest
assert m.earliest(None, None) is None
assert m.earliest(datetime(2026, 11, 5), None, datetime(2026, 11, 2, 3)) == datetime(2026, 11, 2, 3)

# --- --check text
lines = m.describe_check(m.plan_moves(D('105000'), {2: D('5000'), 3: D('-10')}, {1: None, 2: 1, 3: 1}),
                         {2: 'Vegetables', 3: 'Fruit'})
txt = '\n'.join(lines)
assert 'Vegetables' in txt and 'NEGATIVE' in txt and 'Fruit' in txt
assert 'Main Cash pehle : Rs. 105,000.00' in txt and 'Main Cash baad  : Rs. 100,000.00' in txt
print('test_child_cash_migration_pure OK')
