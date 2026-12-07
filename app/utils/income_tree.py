"""Income Sources: pure tree / rollup helpers (no Django, easy to test).

A source can have a parent. Entries (daily income / expense) are stored on any source.
The total of a parent = its own entries + the entries of every child below it (any depth).
Each entry is counted exactly once, so the sum of all top-level (parent) totals = grand total.
"""
from decimal import Decimal

ZERO = Decimal('0')


def build_children_map(pairs):
    """pairs: iterable of (id, parent_id) -> {parent_id: [child ids]} (None = top level)."""
    out = {}
    for sid, pid in pairs:
        out.setdefault(pid, []).append(sid)
    return out


def descendant_ids(children_map, root_id, include_self=True):
    """All ids below root_id (any depth). Safe against accidental cycles."""
    seen = set()
    order = [root_id] if include_self else []
    stack = list(children_map.get(root_id, []))
    while stack:
        cur = stack.pop()
        if cur in seen or cur == root_id:
            continue
        seen.add(cur)
        order.append(cur)
        stack.extend(children_map.get(cur, []))
    return order


def would_create_cycle(parent_of, node_id, new_parent_id):
    """True if making new_parent_id the parent of node_id breaks the tree
    (node as its own parent, or parent being one of node's descendants).
    parent_of: {id: parent_id}."""
    if new_parent_id is None:
        return False
    cur, hops = new_parent_id, 0
    while cur is not None and hops <= len(parent_of) + 1:
        if cur == node_id:
            return True
        cur = parent_of.get(cur)
        hops += 1
    return False


def rollup(children_map, own):
    """own: {id: (income, expense)} of entries stored directly on that id.
    Returns {id: (income, expense)} including every descendant, for ids present in the tree or in own."""
    ids = set(own)
    for pid, kids in children_map.items():
        if pid is not None:
            ids.add(pid)
        ids.update(kids)

    result = {}
    for sid in ids:
        inc = exp = ZERO
        for d in descendant_ids(children_map, sid, include_self=True):
            i, e = own.get(d, (ZERO, ZERO))
            inc += i or ZERO
            exp += e or ZERO
        result[sid] = (inc, exp)
    return result


def flatten_tree(children_map, names, root_ids=None):
    """Depth-first list of (id, depth) in name order, parents before their children."""
    def key(i):
        return (names.get(i, '') or '').lower()

    out = []
    visited = set()

    def walk(sid, depth):
        if sid in visited:
            return
        visited.add(sid)
        out.append((sid, depth))
        for c in sorted(children_map.get(sid, []), key=key):
            walk(c, depth + 1)

    roots = children_map.get(None, []) if root_ids is None else root_ids
    for r in sorted(roots, key=key):
        walk(r, 0)
    return out


def profit(income, expense):
    return (income or ZERO) - (expense or ZERO)


def sales_link_conflict(linked, candidate):
    """Stop the same sale being counted twice.
    linked: [(source_id, warehouse_id or None)] of the OTHER sources already linked to Sales.
    candidate: (source_id, warehouse_id or None) being saved.
    Returns an error text, or None when it is fine.
    A source with no warehouse counts ALL sales, so it cannot live next to any other sales link;
    otherwise every linked source needs its own warehouse."""
    cid, cwh = candidate
    others = [(i, w) for i, w in linked if i != cid]
    if not others:
        return None
    if cwh is None:
        return 'Another source is already linked to Sales. A source counting ALL sales cannot be used together with it - choose a warehouse.'
    for _i, w in others:
        if w is None:
            return 'Another source is already linked to ALL sales. Give that source a warehouse first, or do not link this one.'
        if w == cwh:
            return 'Another source is already linked to the sales of this warehouse (the same sales would be counted twice).'
    return None


def return_unit_cost(cost_total, sale_qty, fallback_price):
    """Unit cost of returned goods = cost the goods left stock at (cost_total / sale_qty of the original
    sale lines). An old sale without a saved cost falls back to the return price (same as the stock does)."""
    from decimal import Decimal
    if cost_total and sale_qty:
        return (Decimal(str(cost_total)) / Decimal(str(sale_qty))).quantize(Decimal('0.01'))
    return Decimal(str(fallback_price or 0))
