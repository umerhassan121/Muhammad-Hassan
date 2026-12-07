"""Income Sources: profit ki raftaar (speed) aur 1 / 2 / 3 saal baad ka andaza - ROZ naya, sirf 1 din ke data se bhi.

Pure helper (Django ke baghair, test ho sakta hai). Input: ROZ ka profit (purana pehle), kal tak ka.
Aaj ka adhoora din kabhi nahi ginta. Kam az kam 1 din ka data chahiye; jaise jaise data barhta hai andaza behtar hota hai:
  1 - 27 din : sirf abhi ka level (ausat) aage barhta hai, trend nahi (itne kam din se seedhi lakeer bharosemand nahi)
  28+ din    : trend (seedhi lakeer) bhi nikalta hai
  364+ din   : "achha" bharosa
Figures "mahine ke barabar" (roz ka profit x MONTH_DAYS) dikhaye jate hain. Yeh sirf ANDAZA hai: bazaar, mausam, rate,
nayi cheezein is mein nahi hotin.

Teen andaze (scenario):
  flat   = abhi ka level (pichhle 84 din ka ausat) waisa hi rahe
  trend  = seedhi lakeer (linear regression) jaisi abhi chal rahi hai  <- main andaza (28+ din ke baad; us se pehle flat jaisa)
  growth = har mahine ek fisad barhe / ghate (trend se nikla hua, +5% / -3% mahine tak hadd)
"""
from datetime import date, timedelta

BLOCK_DAYS = 28                    # chart / "har 28 din" dikhane ki ikai
PER_YEAR = 13                      # 13 x 28 = 364 din = 1 saal
YEAR_DAYS = BLOCK_DAYS * PER_YEAR  # 364
HORIZONS = (YEAR_DAYS, 2 * YEAR_DAYS, 3 * YEAR_DAYS)     # 1, 2, 3 saal (dino mein)
MIN_DAYS = 1                       # kam az kam itne din (kal tak) ka data chahiye
MIN_TREND_DAYS = BLOCK_DAYS        # is se kam din par trend nahi nikalta (sirf level)
RECENT_DAYS = 84                   # "abhi ka level" = pichhle itne din ka ausat
WINDOW = 2 * YEAR_DAYS             # sirf pichhle 728 din (2 saal) dekhte hain
MONTH_DAYS = YEAR_DAYS / 12.0      # "mahine ke barabar" = roz ka profit x 30.33
Z80 = 1.2816                       # 80% range ke liye
GROWTH_CAP = (-0.03, 0.05)         # mahine ki growth ki hadd (compound andaze mein)


def day_range(end_day, count=WINDOW):
    """[date] of `count` days, the last one being end_day. Oldest first."""
    return [end_day - timedelta(days=count - 1 - i) for i in range(count)]


def trim_series(series):
    """Drop the leading days with no activity at all (a source that started later); keep the last WINDOW days."""
    s = list(series)
    while s and not s[0]:
        s.pop(0)
    return s[-WINDOW:]


def _linreg(ys):
    n = len(ys)
    xs = range(n)
    mx, my = (n - 1) / 2.0, sum(ys) / float(n)
    den = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0
    return slope, my - slope * mx          # slope per day, intercept


def _value(kind, d, base, level, slope, g_day):
    """Daily profit `d` days after the last day."""
    if kind == 'flat':
        return base
    if kind == 'trend':
        return level + slope * d
    return level * (1 + g_day) ** d if level > 0 else level + slope * d


def analyze(series):
    """series = DAILY profits oldest -> newest (complete days only, up to yesterday).
    Returns None when there is no history at all, else a dict (see keys below).
    All money figures in the result are "mahine ke barabar" (daily x MONTH_DAYS) unless noted."""
    ys = [float(v) for v in trim_series(series)]
    n = len(ys)
    if n < MIN_DAYS:
        return None
    avg_d = sum(ys) / n
    recent = ys[-RECENT_DAYS:]
    base_d = sum(recent) / len(recent)                             # flat andaza: pichhle 84 din ka ausat
    prev = ys[-2 * RECENT_DAYS:-RECENT_DAYS]
    prev_d = sum(prev) / len(prev) if len(prev) == RECENT_DAYS else None   # pehle ke poore 84 din (168+ din par)

    trend_ready = n >= MIN_TREND_DAYS
    if trend_ready:
        slope_d, icpt = _linreg(ys)
        level_d = icpt + slope_d * (n - 1)                        # trend value of the latest day (smooths a lucky / bad day)
    else:
        slope_d, icpt = 0.0, avg_d                                # bohat kam din: sirf level, koi trend nahi
        level_d = avg_d
    tiny = abs(slope_d) * BLOCK_DAYS < (abs(avg_d) * 0.005 if avg_d else 1e-9)   # 28 din mein 0.5% se kam badlaav
    if not trend_ready:
        direction = 'new'
    elif tiny or slope_d == 0:
        direction = 'flat'
    else:
        direction = 'up' if slope_d > 0 else 'down'

    # monthly compound rate implied by the trend, kept inside GROWTH_CAP, then turned into a daily rate
    g_month = (slope_d * MONTH_DAYS / level_d) if level_d > 0 else 0.0
    g_month = min(max(g_month, GROWTH_CAP[0]), GROWTH_CAP[1])
    g_day = (1 + g_month) ** (1.0 / MONTH_DAYS) - 1

    # Range (80%): roz ke utar-chadhao (std) se. 2 din se kam par nikal nahi sakti (None).
    if n >= 2:
        if trend_ready:
            resid = [y - (icpt + slope_d * i) for i, y in enumerate(ys)]
            sigma = (sum(r * r for r in resid) / (n - 2)) ** 0.5
            mx = (n - 1) / 2.0
            den = sum((x - mx) ** 2 for x in range(n))
            se = lambda d: sigma * (1.0 / n + (mx + d) ** 2 / den) ** 0.5
        else:
            sigma = (sum((y - avg_d) ** 2 for y in ys) / (n - 1)) ** 0.5
            se = lambda d: sigma / (len(recent) ** 0.5)
    else:
        se = None

    scenarios = {}
    for kind in ('flat', 'trend', 'growth'):
        f = lambda d, k=kind: _value(k, d, base_d, level_d, slope_d, g_day)
        rows = []
        for h in HORIZONS:
            rows.append({'days': h, 'years': h // YEAR_DAYS,
                         'monthly': f(h) * MONTH_DAYS,                                        # us waqt "mahine" ka profit
                         'low': (f(h) - Z80 * se(h)) * MONTH_DAYS if se else None,           # 80% range
                         'high': (f(h) + Z80 * se(h)) * MONTH_DAYS if se else None,
                         'year_total': sum(f(d) for d in range(h - YEAR_DAYS + 1, h + 1)),    # us saal ka kul profit
                         'cumulative': sum(f(d) for d in range(1, h + 1))})                   # abhi se us tak ka kul
        scenarios[kind] = rows

    conf = 'good' if n >= YEAR_DAYS else 'medium' if n >= MIN_TREND_DAYS else 'low'
    slope_28 = slope_d * BLOCK_DAYS * MONTH_DAYS                  # "mahine ke barabar" profit mein har 28 din ka badlaav
    return {
        'days_used': n, 'avg': avg_d * MONTH_DAYS, 'last3': base_d * MONTH_DAYS,
        'prev3': prev_d * MONTH_DAYS if prev_d is not None else None,
        'change_3m_pct': ((base_d - prev_d) / abs(prev_d) * 100.0) if prev_d else None,
        'slope': slope_28, 'slope_pct': (slope_d * BLOCK_DAYS / abs(avg_d) * 100.0) if (avg_d and trend_ready) else None,
        'level': level_d * MONTH_DAYS, 'growth_rate_pct': g_month * 100.0,
        'week_incomplete': n < 7, 'direction': direction, 'trend_ready': trend_ready, 'confidence': conf, 'scenarios': scenarios,
        'fitted': [(icpt + slope_d * i) * MONTH_DAYS for i in range(n)], 'actual': [y * MONTH_DAYS for y in ys],
        '_p': (base_d, level_d, slope_d, g_day),
    }


def chart_data(a, last_day, steps=3 * PER_YEAR):
    """Chart ke liye: ab tak ka profit 28-din blocks mein (aakhri block poora, sab se purana adhoora ho sakta hai) aur
    aage `steps` blocks ka andaza. Sab "mahine ke barabar". Returns dict of labels + 5 series."""
    n = a['days_used']
    base_d, level_d, slope_d, g_day = a['_p']
    cuts = list(range(n, 0, -BLOCK_DAYS))                          # har block ka aakhri din (index+1), naya pehle
    spans = [(max(c - BLOCK_DAYS, 0), c) for c in cuts][::-1]      # [(start, stop)] purana pehle
    fmt = lambda d: d.strftime('%d %b %y')
    first_day = last_day - timedelta(days=n - 1)
    labels_a = [fmt(first_day + timedelta(days=stop - 1)) for _, stop in spans]
    avg = lambda xs, lo, hi: sum(xs[lo:hi]) / float(hi - lo)
    actual = [round(avg(a['actual'], lo, hi)) for lo, hi in spans]
    fitted = [round(avg(a['fitted'], lo, hi)) for lo, hi in spans]
    used = len(spans)
    fut_days = [BLOCK_DAYS * t for t in range(1, steps + 1)]
    labels_f = [fmt(last_day + timedelta(days=d)) for d in fut_days]
    out = {'labels': labels_a + labels_f, 'actual': actual + [None] * steps, 'fitted': fitted + [None] * steps}
    for kind in ('flat', 'trend', 'growth'):
        v = lambda d, k=kind: round(_value(k, d, base_d, level_d, slope_d, g_day) * MONTH_DAYS)
        out[kind] = [None] * (used - 1) + [v(0)] + [v(d) for d in fut_days]
    return out


def target_status(a, kind, target_monthly):
    """Mahine ke profit ke target ka hisab. target_monthly = "mahine ke barabar" Rs.
    Returns dict: now (abhi ka level), gap, pct, daily_needed, daily_now, reached (bool),
    days_to_reach (None = 3 saal mein nahi / ya pehle se poora), when (None ya din ginti)."""
    if not a or not target_monthly or target_monthly <= 0:
        return None
    base_d, level_d, slope_d, g_day = a['_p']
    now = a['last3']
    out = {'target': float(target_monthly), 'now': now, 'gap': float(target_monthly) - now,
           'pct': max(now, 0.0) / float(target_monthly) * 100.0,
           'daily_needed': float(target_monthly) / MONTH_DAYS, 'daily_now': now / MONTH_DAYS,
           'reached': now >= target_monthly, 'days_to_reach': None, 'within_3y': False}
    out['times_needed'] = (float(target_monthly) / now) if now > 0 else None      # abhi se kitne guna chahiye
    if out['reached']:
        return out
    best = now
    for d in range(1, HORIZONS[-1] + 1):
        val = _value(kind, d, base_d, level_d, slope_d, g_day) * MONTH_DAYS
        best = max(best, val)
        if out['days_to_reach'] is None and val >= target_monthly:
            out['days_to_reach'], out['within_3y'] = d, True
    out['max_3y'] = best                                           # is andaze mein 3 saal tak ka sab se bara mahina
    # Sab se tez rafta (har mahine +5%) par bhi 3 saal baad kitna: yeh ek upar ki hadd hai, andaza nahi
    top = max(level_d, base_d, 0.0) * MONTH_DAYS
    out['cap_3y'] = top * (1 + GROWTH_CAP[1]) ** (HORIZONS[-1] / MONTH_DAYS)
    out['years_at'] = years_at_growth(now, target_monthly)
    return out


GROWTH_STEPS = (0.01, 0.02, 0.03, 0.05)        # har mahine 1% / 2% / 3% / 5%


def years_at_growth(now, target, rates=GROWTH_STEPS):
    """[(rate_pct, saal)]: agar mahine ka profit har mahine `rate` se barhe to target kitne saal mein banega.
    now <= 0 par hisab nahi banta (None)."""
    import math
    if not now or now <= 0 or target <= now:
        return None
    return [(r * 100.0, math.log(target / now) / math.log(1 + r) / 12.0) for r in rates]
