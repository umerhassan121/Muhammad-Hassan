"""Main Cash ke har harkat (CashTransaction) ke saath source ka hissa save karna.

Pehle batwara har baar business records se dobara nikalta tha. Ab har cash entry ke saath
CashSourceShare rows save hoti hain (kis source ka kitna hissa, + ya -). Jo entry kisi source ki nahi
(opening, kharche, loan ...) us ki koi row nahi banti aur woh "Common" me rehti hai.

allocate() / signed() pure hain (Django ke baghair test hote hain); baqi helpers database use karte hain.
"""
from decimal import Decimal, ROUND_DOWN

ZERO = Decimal('0')
CENT = Decimal('0.01')
INFLOW_TYPES = ('deposit', 'sale', 'opening')       # same list CashBalance.update_balance uses

# origin tags (CashSourceShare.origin) - LABELS in income_cash_split.py explain them to the user
ORIGIN_ENTRY, ORIGIN_SAVING, ORIGIN_SERVICE = 'entries', 'saving', 'service'
ORIGIN_SERVICE_COST, ORIGIN_PURCHASE = 'service_cost', 'purchase'
ORIGIN_SALE, ORIGIN_SALE_REFUND = 'sales', 'sale_refund'
ORIGIN_MARKER = 'marker'


def signed(transaction_type, magnitude):
    """+ for money coming into the main cash, - for money going out."""
    magnitude = Decimal(magnitude)
    return magnitude if transaction_type in INFLOW_TYPES else -magnitude


def allocate(amount, weights):
    """Split `amount` between sources by weight, in whole paisa, summing exactly to `amount`.
    weights = {source_id or None: weight}; None means "no source" (Common). Zero / negative weights are
    ignored. Returns {source_id or None: part}. No usable weight -> everything goes to None (Common)."""
    amount = Decimal(amount).quantize(CENT)
    good = {k: Decimal(w) for k, w in weights.items() if w is not None and Decimal(w) > 0}
    total = sum(good.values(), ZERO)
    if amount == 0:
        return {}
    if total <= 0:
        return {None: amount}
    parts, used = {}, ZERO
    for k, w in good.items():
        part = (amount * w / total).quantize(CENT, rounding=ROUND_DOWN)
        parts[k] = part
        used += part
    left = amount - used                      # the few paisa lost to rounding go to the biggest weight
    if left:
        big = max(good, key=lambda k: good[k])
        parts[big] += left
    return {k: v for k, v in parts.items() if v}


def split_shares(amount, shares, child_ids):
    """Pure. Child pocket ka hissa alag karo: returns (main_part, {child_id: part}).
    main_part = amount - child ke hissay (root source / Common / bina source ka hissa Main Cash mein rehta hai).
    Child ke parts amount se zyada na hon (zyada ho to baqi par cap), zero / minus parts chhor diye jate hain."""
    amount = Decimal(str(amount))
    child_ids = set(child_ids or ())
    parts, left = {}, amount
    for sid, part in (shares or {}).items():
        if sid is None or sid not in child_ids or part is None:
            continue
        part = Decimal(str(part))
        if part <= 0 or left <= 0:
            continue
        part = min(part, left)
        parts[sid] = parts.get(sid, ZERO) + part
        left -= part
    return amount - sum(parts.values(), ZERO), parts


def cash_plan(amount, weights, child_ids):
    """Pure. Ek sale / purchase ki cash raqam ka poora nateeja: (main_part, {child_id: part}).
    weights = {source_id or None: item total}. Child ke items ka hissa pocket ka, baqi main cash ka.
    Misaal: poori sale child ki -> (0, {child: amount}); udhaar (amount 0) -> (0, {})."""
    amount = Decimal(str(amount or 0))
    if amount <= 0:
        return ZERO, {}
    return split_shares(amount, shares_for(amount, weights), child_ids)


def weights_from_items(items, parent_item_ids=(), parent_amounts=None, parent_sources=None):
    """Pure. items = [(item_id, source_id or None, amount)]. {source_id or None: total}.
    'Parent ke paise se' wale items: jitna hissa parent ka hai (parent_amounts {item_id: raqam}; na ho to poora item,
    parent_item_ids) source (child) se NAHI jorte - wo parent ke cash se katta hai. Item ka baqi hissa source ke apne
    cash (pocket) ka rehta hai.
    parent_sources = {item_id: parent_source_id}: parent ka hissa us PARENT source ke naam par (us ke hissay se katta
    hai, root ho to Main Cash mein us ka hissa, child ho to uska pocket). Na ho to None (Common / main cash)."""
    skip = set(parent_item_ids or ())
    pa = {k: Decimal(str(v or 0)) for k, v in (parent_amounts or {}).items()}
    ps = dict(parent_sources or {})
    out = {}
    for item_id, sid, amt in items:
        amt = Decimal(str(amt or 0))
        if item_id in pa:
            par = min(max(pa[item_id], ZERO), amt)
        else:
            par = amt if item_id in skip else ZERO
        if par:
            key = ps.get(item_id)
            out[key] = out.get(key, ZERO) + par
        if amt - par:
            out[sid] = out.get(sid, ZERO) + (amt - par)
    return out


def combine_shares(parts):
    """Pure. Kai {source_id: part} dicts ka jor (kai bills ki ek hi payment ke liye)."""
    out = {}
    for d in parts:
        for k, v in (d or {}).items():
            out[k] = out.get(k, ZERO) + Decimal(str(v))
    return out


def shares_for(amount, weights):
    """Like allocate() but without the Common part: {source_id: part} - what update_balance(shares=...) takes."""
    return {k: v for k, v in allocate(amount, weights).items() if k is not None}


# ----------------------------------------------------------------------------- database helpers
def source_id_for_product(product, warehouse_id):
    """The income source this product counts under (same rule as purchases / parent due), or None."""
    from app.utils.income_parent_due import child_source_for
    src = child_source_for(product, warehouse_id)
    return src.id if src else None


def sale_weights(sale):
    """{source_id or None: item total} for one sale - used to split cash received for / refunded on it."""
    from app.models import SaleItem
    out, cache = {}, {}
    for pid, cat, amt in (SaleItem.objects.filter(sale=sale)
                          .values_list('product_id', 'product__category_id', 'total_amt')):
        key = (cat, sale.warehouse_id)
        if key not in cache:
            from types import SimpleNamespace
            cache[key] = source_id_for_product(SimpleNamespace(category_id=cat), sale.warehouse_id)
        out[cache[key]] = out.get(cache[key], ZERO) + Decimal(amt or 0)
    return out


def purchase_weights(purchase):
    """{source_id or None: item total} for one purchase bill. Item ka jitna hissa parent se liya gaya
    (ParentDue 'use' row ki raqam) wo PARENT source ke naam par ginaya jata hai - us ka paisa parent ke cash se
    katta hai (root parent ho to Main Cash mein uska hissa); baqi hissa source ke apne cash ka."""
    from app.models import ParentDue, PurchaseItem
    items, cache = [], {}
    for iid, cat, amt in (PurchaseItem.objects.filter(purchase=purchase)
                          .values_list('id', 'product__category_id', 'total_amt')):
        key = (cat, purchase.warehouse_id)
        if key not in cache:
            from types import SimpleNamespace
            cache[key] = source_id_for_product(SimpleNamespace(category_id=cat), purchase.warehouse_id)
        items.append((iid, cache[key], amt))
    parent_amounts, parent_sources = {}, {}
    for iid, amt, parent_id in (ParentDue.objects.filter(kind='use', purchase_item__purchase=purchase)
                                .values_list('purchase_item_id', 'amount', 'source__parent_id')):
        parent_amounts[iid] = parent_amounts.get(iid, ZERO) + Decimal(amt or 0)
        parent_sources[iid] = parent_id
    return weights_from_items(items, parent_amounts=parent_amounts, parent_sources=parent_sources)


def sale_shares(sale, amount):
    """{source_id: part} of `amount` (cash received for / refunded on `sale`)."""
    try:
        return shares_for(amount, sale_weights(sale))
    except Exception:                         # tagging must never stop a sale / payment
        import logging
        logging.getLogger(__name__).exception('sale_shares failed for sale %s: cash goes to main cash', getattr(sale, 'pk', None))
        return {}


def purchase_shares(purchase, amount):
    try:
        return shares_for(amount, purchase_weights(purchase))
    except Exception:
        import logging
        logging.getLogger(__name__).exception('purchase_shares failed for purchase %s: cash from main cash', getattr(purchase, 'pk', None))
        return {}


def purchase_shares_multi(pairs):
    """[(purchase, amount)] - ek payment jo kai bills mein bati ho: har bill ka apna hissa, phir jor."""
    return combine_shares(purchase_shares(p, a) for p, a in pairs if p is not None and a)


def write_shares(txn, transaction_type, shares, origin):
    """Save one CashSourceShare row per source for the CashTransaction `txn`."""
    from app.models import CashSourceShare
    rows = [CashSourceShare(txn=txn, source_id=sid, origin=origin, amount=signed(transaction_type, part))
            for sid, part in (shares or {}).items() if sid is not None and part]
    if rows:
        CashSourceShare.objects.bulk_create(rows)
        for r in rows:
            add_to_total(r.source_id, r.origin, r.amount)


def add_to_total(source_id, origin, delta):
    """Add `delta` to the stored total of (source, origin) - atomic in the database (F expression)."""
    from django.db.models import F
    from app.models import CashSourceTotal
    qs = CashSourceTotal.objects.filter(source_id=source_id, origin=origin)
    if qs.update(amount=F('amount') + delta):
        return
    _row, created = CashSourceTotal.objects.get_or_create(source_id=source_id, origin=origin,
                                                          defaults={'amount': delta})
    if not created:                       # another request made the row a moment ago: add on top of it
        qs.update(amount=F('amount') + delta)
