"""Purchase screen: jo product chuna jaye uski category ke Income Source ka cash dikhao, taake pata chale ke
"Parent ke paise se" lena hai ya nahi. Source wahi hai jo ParentDue / Income Sources istemal karte hain
(income_parent_due.child_source_for): category-linked source, warna warehouse-linked sales source.

describe() pure hai (Django ke baghair test hota hai); info_for_products() database se cash parhta hai."""


from decimal import Decimal

ZERO = Decimal('0')


def parent_portions(rows, cash):
    """Pure. Ek child source ke items mein se parent se SIRF utna lo jitni kami ho (poori purchase nahi).

    rows = [(key, amount, ticked)] - is source ke SAB items (key: item ya index). cash = us source ka apna cash.
    kami = (sab items ka jor) - cash; parent se kami hi li jati hai, aur wo bhi sirf 'Parent ke paise se' tick wale
    items par (tick wale items ke jor se zyada nahi). Cash kafi ho to parent se kuch nahi.
    Returns {key: parent ka hissa} - sirf wo items jin ka hissa > 0 ho."""
    rows = [(k, Decimal(str(a or 0)), bool(t)) for k, a, t in rows]
    total = sum((a for _k, a, _t in rows), ZERO)
    ticked_total = sum((a for _k, a, t in rows if t), ZERO)
    left = min(max(total - Decimal(str(cash or 0)), ZERO), ticked_total)
    out = {}
    for k, a, t in rows:
        if not t or left <= 0 or a <= 0:
            continue
        part = min(a, left)
        out[k] = part
        left -= part
    return out


def parent_autopay(by_source, bill_total):
    """Pure. Jab koi item parent ke paise se liya jaye (parent ka hissa > 0), to wo bill vendor ko paid mana jata hai:
    cash se poora bill ada hota hai (parent ka hissa Main Cash se, baqi har source ke apne pocket se - wahi taqseem
    jo purchase_shares pehle se karta hai). Is liye vendor ka outstanding nahi banta.

    by_source = [(rows, cash)] - bill ke har CHILD source ke liye uske sab items (key, amount, ticked) aur uska apna cash.
    Agar kisi source ki kami (kharch - apna cash) parent se poori na ho (tick kam / na hon), to poora bill cash se ada
    nahi ho sakta (pocket kam parta) - is surat mein auto-pay NAHI hota, form "Kami" dikhata hai.
    Returns: bill_total, ya 0 (kuch auto-pay nahi)."""
    any_parent = False
    for rows, cash in by_source:
        total = sum((Decimal(str(a or 0)) for _k, a, _t in rows), ZERO)
        from_parent = sum(parent_portions(rows, cash).values(), ZERO)
        if max(total - Decimal(str(cash or 0)), ZERO) - from_parent > 0:
            return ZERO
        if from_parent > 0:
            any_parent = True
    return Decimal(str(bill_total or 0)) if any_parent else ZERO


def describe(source_id, name, is_child, parent_name, cash, parent_id=None, parent_cash=0):
    """Ek product ke source ki maloomat (JSON ke qabil). cash = us source ka apna cash (child ka pocket, root ka
    Main Cash mein hissa). parent_id / parent_cash = parent source aur uska majooda cash (child ho to)."""
    return {'found': True, 'source_id': source_id, 'source': name, 'is_child': bool(is_child),
            'parent': parent_name or '', 'cash': float(cash),
            'parent_id': parent_id, 'parent_cash': float(parent_cash or 0)}


def info_for_products(products, warehouse_id):
    """{str(product_id): describe(...) ya {'found': False}}. Har source ka cash ek hi baar nikalta hai."""
    from app.utils import source_cash
    from app.utils.income_parent_due import child_source_for
    cash_cache, out = {}, {}
    for p in products:
        src = child_source_for(p, warehouse_id or None)
        if src is None:
            out[str(p.pk)] = {'found': False}
            continue
        if src.pk not in cash_cache:
            cash_cache[src.pk] = source_cash.source_cash_balance(src.pk)
        parent_cash = 0
        if src.parent_id:                       # parent ka majooda cash (root: Main Cash mein hissa, child: pocket)
            if src.parent_id not in cash_cache:
                cash_cache[src.parent_id] = source_cash.source_cash_balance(src.parent_id)
            parent_cash = cash_cache[src.parent_id]
        out[str(p.pk)] = describe(src.pk, src.name, src.parent_id is not None,
                                  src.parent.name if src.parent_id else '', cash_cache[src.pk],
                                  src.parent_id, parent_cash)
    return out
