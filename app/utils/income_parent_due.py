"""Purchase item bought with the PARENT's money -> the child source owes it back. The money itself leaves the main cash
when the purchase is paid (Step 4); paying back is a real transfer child cash -> main cash (Step 6).

Which child source an item belongs to is the same rule the Income Sources use to count purchases:
  * category-linked sources: the source that owns the product's category;
  * warehouse-linked sources: the source linked to the purchase's warehouse (or the one counting all warehouses).
Only a CHILD source can owe its parent; anything else is refused with a clear message.
"""
from decimal import Decimal


def child_source_for(product, warehouse_id):
    """The income source this purchased product counts under, or None."""
    from app.models import IncomeSource, IncomeSourceCategory
    if getattr(product, 'category_id', None):
        link = (IncomeSourceCategory.objects.filter(category_id=product.category_id, source__is_active=True)
                .select_related('source').first())
        if link:
            return link.source
    sales = list(IncomeSource.objects.filter(link_type='sales', is_active=True))
    for src in sales:
        if src.link_warehouse_id and str(src.link_warehouse_id) == str(warehouse_id):
            return src
    for src in sales:
        if not src.link_warehouse_id:
            return src
    return None


def record_purchase_due(item, purchase, user, when, amount=None):
    """Write the 'use' row for one ticked purchase item. `amount` = only the part taken from the parent
    (default: the whole item). Raises ValueError (text for the user) when it cannot."""
    from app.models import ParentDue
    src = child_source_for(item.product, purchase.warehouse_id)
    name = item.product.name
    if src is None:
        raise ValueError('"%s": is item ka koi Income Source nahi mila (category ya warehouse se jura hua), '
                         'is liye "Parent ke paise se" nahi lag sakta.' % name)
    if src.parent_id is None:
        raise ValueError('"%s": yeh item "%s" ka hai jo parent source hai. Parent ke paise ka dena sirf child source '
                         'par banta hai.' % (name, src.name))
    amount = Decimal(item.total_amt or 0) if amount is None else Decimal(amount)
    if amount <= 0:
        return None
    return ParentDue.objects.create(
        source=src, entry_date=when, kind='use', amount=amount, purchase_item=item, created_by=user,
        note=('Purchase #%s - %s' % (purchase.bill_no or purchase.pk, name))[:255])


def record_purchase_dues(entries, purchase, user, when):
    """entries = [(item, ticked)] for the whole bill. Parent se SIRF kami li jati hai (poori purchase nahi):
    har child source ke items ka jor us source ke apne cash se zyada ho, to sirf utna (tick wale items par) parent
    ka 'use' banta hai. Source ka cash kafi ho to parent se kuch nahi liya jata. Returns {item_id: parent ka hissa}."""
    from app.utils import source_cash
    from app.utils.purchase_source_cash import parent_portions
    by_src, srcs = {}, {}
    for item, ticked in entries:
        src = child_source_for(item.product, purchase.warehouse_id)
        if ticked:
            if src is None:
                raise ValueError('"%s": is item ka koi Income Source nahi mila (category ya warehouse se jura hua), '
                                 'is liye "Parent ke paise se" nahi lag sakta.' % item.product.name)
            if src.parent_id is None:
                raise ValueError('"%s": yeh item "%s" ka hai jo parent source hai. Parent ke paise ka dena sirf '
                                 'child source par banta hai.' % (item.product.name, src.name))
        if src is None or src.parent_id is None:
            continue
        srcs[src.pk] = src
        by_src.setdefault(src.pk, []).append((item, ticked))
    taken = {}
    for sid, rows in by_src.items():
        if not any(t for _i, t in rows):
            continue
        parts = parent_portions([(i.pk, i.total_amt, t) for i, t in rows], source_cash.source_cash_balance(sid))
        for item, _t in rows:
            part = parts.get(item.pk)
            if part:
                record_purchase_due(item, purchase, user, when, amount=part)
                taken[item.pk] = part
    return taken


def _child_groups(lines, warehouse_id):
    """lines = [(product, amount, ticked)] -> ({source_pk: [(key, amount, ticked)]}, bill total). Sirf CHILD sources."""
    groups, total = {}, Decimal('0')
    for product, amount, ticked in lines:
        amount = Decimal(str(amount or 0))
        total += amount
        src = child_source_for(product, warehouse_id)
        if src is None or src.parent_id is None:
            continue
        groups.setdefault(src.pk, []).append((len(groups.get(src.pk, [])), amount, ticked))
    return groups, total


def parent_autopay_amount(lines, warehouse_id):
    """lines = [(product, amount, ticked)] for the whole bill. Returns the cash amount that must count as PAID to the
    vendor because part of the bill is funded by the parent (the whole bill; else 0). Same rule the purchase form
    uses in the browser, so form and server agree."""
    from app.utils import source_cash
    from app.utils.purchase_source_cash import parent_autopay
    groups, total = _child_groups(lines, warehouse_id)
    by_source = [(rows, source_cash.source_cash_balance(sid)) for sid, rows in groups.items()]
    return parent_autopay(by_source, total)


def parent_shortfalls(lines, warehouse_id):
    """Is bill ke liye har PARENT source se kitna chahiye aur us ke paas kitna cash hai (us ka apna hissa - root ho to Main
    Cash mein uska hissa, child ho to uska pocket). Returns [(parent_name, has, need)] sirf unka jin ke paas kam ho."""
    from app.models import IncomeSource
    from app.utils import source_cash
    from app.utils.purchase_source_cash import parent_portions
    groups, _total = _child_groups(lines, warehouse_id)
    need = {}
    for sid, rows in groups.items():
        if any(t for _k, _a, t in rows):
            part = sum(parent_portions(rows, source_cash.source_cash_balance(sid)).values(), Decimal('0'))
            if part > 0:
                pid = IncomeSource.objects.values_list('parent_id', flat=True).get(pk=sid)
                need[pid] = need.get(pid, Decimal('0')) + part
    out = []
    for pid, amount in need.items():
        has = source_cash.source_cash_balance(pid)
        if amount > has:
            out.append((IncomeSource.objects.values_list('name', flat=True).get(pk=pid), has, amount))
    return out
