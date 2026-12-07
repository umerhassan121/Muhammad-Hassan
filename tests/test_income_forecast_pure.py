import importlib.util
from datetime import date, timedelta
spec = importlib.util.spec_from_file_location(
    'fc', __file__.replace('tests/test_income_forecast_pure.py', 'app/utils/income_forecast.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
MD = m.MONTH_DAYS
assert m.YEAR_DAYS == 364 and m.HORIZONS == (364, 728, 1092) and m.MIN_DAYS == 1

# --- sirf 1 din ka data bhi andaza deta hai (flat), trend nahi ---
r = m.analyze([100])
assert r is not None and r['days_used'] == 1 and r['direction'] == 'new' and not r['trend_ready']
assert r['confidence'] == 'low' and r['slope'] == 0
for kind in ('flat', 'trend', 'growth'):
    rows = r['scenarios'][kind]
    assert [x['years'] for x in rows] == [1, 2, 3]
    assert all(abs(x['monthly'] - 100 * MD) < 1e-6 for x in rows)                 # roz 100 => mahine ke ~3033
    assert abs(rows[0]['year_total'] - 100 * 364) < 1e-6
    assert abs(rows[2]['cumulative'] - 100 * 1092) < 1e-6
assert m.analyze([]) is None and m.analyze([0, 0, 0]) is None                      # bilkul data nahi
assert m.analyze([0, 0, 50])['days_used'] == 1                                      # leading empty days dropped
assert m.analyze([-40])['scenarios']['trend'][0]['monthly'] < 0                     # 1 din ka nuqsan bhi chalta hai

# --- 27 din: abhi bhi sirf level; 28 din: trend shuru ---
r27 = m.analyze([10 + i for i in range(27)])
assert r27['direction'] == 'new' and r27['slope'] == 0 and r27['confidence'] == 'low'
r28 = m.analyze([10 + i for i in range(28)])
assert r28['trend_ready'] and r28['direction'] == 'up' and r28['confidence'] == 'medium'

# --- Steady rise: +1 Rs har din, 364 din ---
ys = [100 + i for i in range(364)]
r = m.analyze(ys)
assert abs(r['slope'] - 1 * m.BLOCK_DAYS * MD) < 1e-6 and r['direction'] == 'up' and r['confidence'] == 'good'
assert abs(r['level'] - (100 + 363) * MD) < 1e-6
t = r['scenarios']['trend']
assert [x['days'] for x in t] == [364, 728, 1092]
assert abs(t[0]['monthly'] - (463 + 364) * MD) < 1e-6                                # level + slope * 364 din
assert abs(t[0]['year_total'] - sum(463 + d for d in range(1, 365))) < 1e-6
assert abs(t[2]['cumulative'] - sum(463 + d for d in range(1, 1093))) < 1e-6
f = r['scenarios']['flat']
last84 = sum(ys[-84:]) / 84.0
assert all(abs(x['monthly'] - last84 * MD) < 1e-6 for x in f)                        # pichhle 84 din ka ausat
g = r['scenarios']['growth']
assert g[2]['monthly'] > t[2]['monthly'] > t[0]['monthly']                           # compounding beats the straight line
assert r['change_3m_pct'] is not None and r['change_3m_pct'] > 0

assert m.analyze([300 - i for i in range(60)])['direction'] == 'down'
assert m.analyze([500] * 60)['direction'] == 'flat'
big = m.analyze([i * i for i in range(60)])
assert big['growth_rate_pct'] <= 5.0 + 1e-9
assert m.analyze([5.0] * 100)['change_3m_pct'] is None                               # 168 din se kam: muqabla nahi

# --- window: sirf aakhri 728 din ---
assert m.analyze([1.0] * 900)['days_used'] == m.WINDOW

# --- days / chart ---
end = date(2026, 12, 1)
days = m.day_range(end)
assert len(days) == m.WINDOW and days[-1] == end and days[0] == end - timedelta(days=m.WINDOW - 1)
c = m.chart_data(m.analyze([100]), end)                                              # 1 din: ek point + aage ka andaza
assert len(c['labels']) == 1 + 3 * m.PER_YEAR and c['actual'][0] == round(100 * MD) and c['actual'][1] is None
assert c['trend'][0] == c['flat'][0] == round(100 * MD)
r = m.analyze([100 + i for i in range(60)])
c = m.chart_data(r, end)
assert len(c['labels']) == len(c['actual']) == len(c['trend']) == 3 + 3 * m.PER_YEAR        # 60 din = 3 hisse (4+28+28)
assert c['labels'][2] == end.strftime('%d %b %y') and c['labels'][3] == (end + timedelta(days=28)).strftime('%d %b %y')
assert c['trend'][3] > c['trend'][2]
# --- range (80%) ---
assert all(x['low'] is None and x['high'] is None for x in m.analyze([100])['scenarios']['flat'])   # 1 din: range nahi
assert m.analyze([100])['week_incomplete'] and not m.analyze([100] * 7)['week_incomplete']
q = m.analyze([100, 120, 90, 110, 95])['scenarios']['flat'][0]
assert q['low'] < q['monthly'] < q['high']
steady = m.analyze([100.0] * 60)['scenarios']['trend'][0]
assert abs(steady['low'] - steady['monthly']) < 1e-6                                      # bilkul steady => range tang
noisy = [100 + (30 if i % 2 else -30) + i for i in range(120)]
tr = m.analyze(noisy)['scenarios']['trend']
assert (tr[2]['high'] - tr[2]['low']) > (tr[0]['high'] - tr[0]['low']) > 0                 # door ka andaza zyada ghair-yaqeeni
# --- target ---
a = m.analyze([100.0] * 10)                                   # roz 100 => mahine ke ~3033, trend nahi
assert m.target_status(a, 'trend', 0) is None and m.target_status(None, 'trend', 5000) is None
ts = m.target_status(a, 'trend', 2000)
assert ts['reached'] and ts['pct'] > 100                      # pehle se poora
ts = m.target_status(a, 'trend', 6000)
assert not ts['reached'] and not ts['within_3y'] and abs(ts['gap'] - (6000 - 100 * MD)) < 1e-6   # flat: kabhi nahi
assert abs(ts['daily_needed'] - 6000 / MD) < 1e-9
up = m.analyze([100 + i for i in range(60)])                  # barh raha hai
ts = m.target_status(up, 'trend', up['last3'] * 1.5)
assert ts['within_3y'] and ts['days_to_reach'] > 0
assert m.target_status(up, 'flat', up['last3'] * 1.5)['within_3y'] is False
assert m.target_status(up, 'growth', up['last3'] * 1.5)['days_to_reach'] is not None
ts = m.target_status(m.analyze([100.0] * 10), 'trend', 20000)
assert abs(ts['max_3y'] - 100 * MD) < 1e-6 and abs(ts['times_needed'] - 20000 / (100 * MD)) < 1e-6
assert abs(ts['cap_3y'] - 100 * MD * 1.05 ** (1092 / MD)) < 1e-6 and ts['cap_3y'] > ts['max_3y']
assert 'max_3y' not in m.target_status(m.analyze([100.0] * 10), 'trend', 1000)             # pehle se poora
ya = m.target_status(m.analyze([100.0] * 10), 'trend', 20000)['years_at']
import math
assert [r for r, _ in ya] == [1.0, 2.0, 3.0, 5.0]
assert abs(ya[3][1] - math.log(20000 / (100 * MD)) / math.log(1.05) / 12) < 1e-9 and ya[0][1] > ya[3][1]
assert m.years_at_growth(0, 100) is None and m.years_at_growth(500, 400) is None
print('OK')
