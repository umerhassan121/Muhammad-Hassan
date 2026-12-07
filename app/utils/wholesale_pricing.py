"""Wholesale Step 2: qty ke hisaab se wholesale rate.

Qaida:
1) Pehle customer ke group ke tiers dekho. Un mein se jo qty se chhota ya barabar min_qty sab se bada
   ho, wahi rate.
2) Group ke tiers mein koi match na ho (ya customer ka group na ho) to khali-group (sab ke liye) tiers.
3) Kuch na mile to None.
"""


def _pick(tiers, qty):
    """tiers mein se sab se bada min_qty jo qty se chhota/barabar ho. Na mile to None."""
    best = None
    for t in tiers:
        if not getattr(t, 'is_active', True):
            continue
        if t.min_qty <= qty and (best is None or t.min_qty > best.min_qty):
            best = t
    return best


def pick_tier_price(tiers, group_id, qty):
    """Pure function (DB nahi). tiers: objects jin par customer_group_id, min_qty, price, is_active."""
    tiers = list(tiers)
    if group_id is not None:
        hit = _pick([t for t in tiers if t.customer_group_id == group_id], qty)
        if hit is not None:
            return hit.price
    hit = _pick([t for t in tiers if t.customer_group_id is None], qty)
    return hit.price if hit is not None else None


def get_wholesale_price(product, customer, qty, tiers=None):
    """Wholesale rate ya None. `tiers` sirf tests ke liye; warna DB se product ke active tiers."""
    if tiers is None:
        from app.models.trade.wholesale import WholesalePrice
        tiers = WholesalePrice.objects.filter(product=product, is_active=True)
    group_id = getattr(customer, 'group_id', None) if customer is not None else None
    return pick_tier_price(tiers, group_id, qty)


def effective_tiers(tiers, group_id):
    """Pure: customer ko catalog mein dikhane wale tiers [{'min_qty', 'price'}], min_qty ke hisaab se.

    Har min_qty par wohi rate jo get_wholesale_price deta (group wala pehle, warna khali group).
    Barabar rate wale agle tiers chhor diye jate hain.
    """
    tiers = [t for t in tiers
             if getattr(t, 'is_active', True) and t.customer_group_id in (None, group_id)]
    out, last = [], None
    for q in sorted({t.min_qty for t in tiers}):
        price = pick_tier_price(tiers, group_id, q)
        if price is None or price == last:
            continue
        out.append({'min_qty': q, 'price': price})
        last = price
    return out
