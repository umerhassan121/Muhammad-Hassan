"""Income Sources - milan (reconciliation) ke pure helpers. Django ke baghair, taa ke test aasan ho.

Checks:
  A  har sale kisi source mein aayi?         -> compare()
  B  parent ka jor = apna + bachon ka jor     -> rollup_gaps()
  C  ek hi sale do sources mein (overlap)     -> find_overlaps()   (rules = _link_error + income_tree.sales_link_conflict)
  D  manual source ki entry kai din se nahi   -> stale_manual()
"""
from datetime import timedelta
from decimal import Decimal

ZERO = Decimal('0')
TOL = Decimal('0.01')


def compare(expected, got, tol=TOL):
    """(difference, ok). difference = got - expected."""
    diff = (got or ZERO) - (expected or ZERO)
    return diff, abs(diff) <= tol


def rollup_gaps(children_map, own, totals, tol=TOL):
    """own / totals: {id: (income, expense)}. A source's total must equal its own figures plus its
    direct children's totals. Returns [(id, expected_income, expected_expense, got_income, got_expense)]
    for every source where it does not."""
    ids = set(own) | set(totals)
    for pid, kids in children_map.items():
        if pid is not None:
            ids.add(pid)
        ids.update(kids)
    bad = []
    for sid in sorted(ids):
        o_inc, o_exp = own.get(sid, (ZERO, ZERO))
        exp_inc, exp_exp = o_inc, o_exp
        for cid in children_map.get(sid, []):
            c_inc, c_exp = totals.get(cid, (ZERO, ZERO))
            exp_inc += c_inc
            exp_exp += c_exp
        g_inc, g_exp = totals.get(sid, (ZERO, ZERO))
        if abs(exp_inc - g_inc) > tol or abs(exp_exp - g_exp) > tol:
            bad.append((sid, exp_inc, exp_exp, g_inc, g_exp))
    return bad


def find_overlaps(sources):
    """sources: [{'id', 'name', 'link_type' ('manual'|'sales'|'category'), 'warehouse_id' or None, 'cats': [category ids]}].
    Returns [(text, [source names])] - one line per problem (the same sale / purchase counted twice)."""
    sales = [s for s in sources if s['link_type'] == 'sales']
    cats = [s for s in sources if s['link_type'] == 'category']
    out = []
    if sales and cats:
        out.append(('Warehouse-linked aur Category-linked sources saath nahi chal sakte (ek sale do baar ginti hai).',
                    [s['name'] for s in sales + cats]))
    all_sales = [s for s in sales if s['warehouse_id'] is None]
    if all_sales and len(sales) > 1:
        out.append(('Ek source SAB sales ginta hai, aur doosre sales-linked sources bhi hain.',
                    [s['name'] for s in sales]))
    by_wh = {}
    for s in sales:
        if s['warehouse_id'] is not None:
            by_wh.setdefault(s['warehouse_id'], []).append(s['name'])
    for names in by_wh.values():
        if len(names) > 1:
            out.append(('Ek hi warehouse ki sales do sources mein ginti ja rahi hain.', names))
    by_cat = {}
    for s in cats:
        for cid in s['cats']:
            by_cat.setdefault(cid, []).append(s['name'])
    seen = set()
    for names in by_cat.values():
        key = tuple(sorted(set(names)))
        if len(set(names)) > 1 and key not in seen:
            seen.add(key)
            out.append(('Ek hi category do sources mein hai.', sorted(set(names))))
    return out


def stale_manual(manual, last_entry, today, days=3):
    """manual: [(id, name)] active manual sources. last_entry: {id: last entry date}.
    Returns [(id, name, last_date or None, days_since or None)] for sources with no entry in `days` days."""
    limit = today - timedelta(days=days)
    out = []
    for sid, name in manual:
        last = last_entry.get(sid)
        if last is None or last < limit:
            out.append((sid, name, last, (today - last).days if last else None))
    return out


def folder_ids(manual_ids, children_map, has_entry_ids, active_ids):
    """Manual sources that are only a FOLDER: they have at least one active child and have never had an entry of
    their own (the work is written in the children). Check D must not ask for entries on them."""
    has_entry = set(has_entry_ids)
    active = set(active_ids)
    return {sid for sid in manual_ids
            if sid not in has_entry and any(c in active for c in children_map.get(sid, []))}


def pending_today(manual, done_ids):
    """manual: [(id, name)] active manual sources. done_ids: ids that already have an entry today.
    Returns [{'id', 'name'}] of the sources whose entry is still pending, in the given order."""
    done = set(done_ids)
    return [{'id': sid, 'name': name} for sid, name in manual if sid not in done]
