"""Main Cash Balance ka batwara: ROOT sources (bina parent) ka hissa + Common (sirf hisaab, main cash nahi badalta).

Child cash plan (Step 7): Main Cash ab sirf parent ka paisa hai. Har CHILD source ka apna asli cash alag pocket
(SourceCash, app/utils/source_cash.py) mein hai, is liye cash_split() children ko aur ParentDue ko ginta hi nahi:
parent <-> child ka paisa asli transfer hai (main cash <-> pocket). Child ka purana hissa jo abhi tak main cash
mein hai (Step 8 se pehle) Common mein dikhta hai, jab tak move_child_cash_to_pockets na chale.
own_cash_by_source() ka purana poora hisaab (children + parent-due samet) Step 8 ki migration ke liye bacha hai.

Main Cash ek hi rehta hai. Yahan us ke hissay kiye jate hain.

ASAL RECORD: har cash entry ke saath uska source CashSourceShare me save hota hai (app/utils/cash_source.py),
is liye batwara ab dobara hisaab nahi hota. Purani entries ke liye ek baar `manage.py backfill_cash_shares`
chalana hai (woh purane tareeqe se aaj ka hisaab nikal kar opening hissay likh deta hai). Jab tak woh nahi
chala, neeche wala purana hisaab (business records se) use hota hai. Parent <-> child ka paisa (ParentDue)
main cash nahi badalta, is liye woh apni hi table se aata hai.

Purane tareeqe ke mutabiq hissay:

  + manual entry (income - expense, jo cash mein gayi)       -> us source ka hissa
  + sale se mili hui raqam (sale total - customer ka baqi)    -> sales / category-linked source ka hissa
  + service payment, - service ka kharcha                     -> us service ke source ka hissa
  - purchase mein lagi cash (item ke source ko)               -> us source ka hissa
  - saving jama (+ saving nikala)                             -> us source ka hissa
  + parent ka paisa use kiya (child ko)  /  - wapsi           -> parent se child ko, wapsi par child se parent ko
Jo kisi source se nahi juda (opening, kharche, loan wagera) woh "Common" mein rehta hai:
  Common = Main Cash - (sab sources ke hissay), is liye total hamesha main cash ke barabar rehta hai.

build_split() pure hai (Django ke baghair test ho sakta hai); cash_split() database se own banata hai.
"""
from datetime import date
from decimal import Decimal

ZERO = Decimal('0')
_FAR_PAST, _FAR_FUTURE = date(2000, 1, 1), date(2100, 12, 31)


def build_split(main_cash, own, parent_of):
    """own: {source_id: cash share of that source alone}; parent_of: {source_id: parent_id or None}
    -> {'own': {id: x}, 'total': {id: x incl. every child}, 'attributed': sum, 'common': main - attributed}"""
    own = {sid: Decimal(v) for sid, v in own.items()}
    for sid in parent_of:
        own.setdefault(sid, ZERO)
    total = dict(own)
    for sid in parent_of:                      # add every source to all its ancestors (cycle-safe)
        cur, hops, seen = parent_of.get(sid), 0, {sid}
        while cur is not None and cur not in seen and hops < 50:
            total[cur] = total.get(cur, ZERO) + own[sid]
            seen.add(cur)
            cur = parent_of.get(cur)
            hops += 1
    attributed = sum(own.values(), ZERO)
    main = Decimal(main_cash or 0)
    return {'own': own, 'total': total, 'attributed': attributed, 'common': main - attributed, 'main': main}


def root_only(own, parent_of):
    """Pure. own se child sources hata do (parent_of[sid] None nahi) - sirf root sources ke hissay baqi rehte hain.
    '_parts' jaisi non-source keys ko chheda nahi jata."""
    return {k: v for k, v in own.items() if k not in parent_of or parent_of.get(k) is None}


# ----------------------------------------------------------------------------- database part
LABELS = {
    'entries': 'Daily entry se (income - kharcha)',
    'sales': 'Customers se mile paise (bikri)',
    'service': 'Service se mile paise',
    'service_cost': 'Service ka kharcha',
    'purchase': 'Maal kharidne mein lage paise',
    'saving': 'Saving (jama - nikala)',
    'due_in': 'Parent se paisa liya',
    'due_out': 'Child ko paisa diya',
    'repay_out': 'Parent ko paisa wapas kiya',
    'repay_in': 'Child se paisa wapas mila',
    'sale_refund': 'Sale wapas hui (paise lauta diye)',
    'opening': 'Pehle ka hisaab',
    'loan_in': 'Udhaar liya',
    'loan_out': 'Udhaar diya',
    'loan_repay_in': 'Udhaar ki wapsi mili',
    'loan_repay_out': 'Udhaar wapas kiya',
    'adjust': 'Durusti (ulta kiya)',
}


def _add(out, sid, amount, part=None):
    """out = {sid: total}; out['_parts'] = {sid: {part: amount}} so the page can explain every figure."""
    if sid is None or not amount:
        return
    amount = Decimal(amount)
    out[sid] = out.get(sid, ZERO) + amount
    if part:
        pp = out.setdefault('_parts', {}).setdefault(sid, {})
        pp[part] = pp.get(part, ZERO) + amount


def shares_ready():
    """True once the opening snapshot (backfill_cash_shares) has been taken: from then on the recorded
    CashSourceShare rows are the truth."""
    from app.models import CashSourceShare
    return CashSourceShare.objects.filter(origin='marker').exists()


def _recorded_own():
    """{source_id: share} from the STORED totals (CashSourceTotal: one row per source and origin), so the page
    does not add up the whole history. The totals are kept in step by write_shares; rebuild_totals() repairs them."""
    from app.models import CashSourceTotal
    out = {}
    for sid, origin, tot in CashSourceTotal.objects.values_list('source_id', 'origin', 'amount'):
        _add(out, sid, tot, origin)
    return out


def _totals_from_rows():
    """{(source_id, origin): sum} added up from the real CashSourceShare rows (the slow, exact way)."""
    from app.models import CashSourceShare
    return {(sid, origin): tot for sid, origin, tot in
            CashSourceShare.objects.exclude(origin='marker').exclude(source__isnull=True)
            .order_by().values_list('source_id', 'origin').annotate(t=_sum('amount'))}


def rebuild_totals():
    """Throw the stored totals away and add them up again from the real rows. Returns the number of totals."""
    from django.db import transaction
    from app.models import CashSourceTotal
    with transaction.atomic():
        CashSourceTotal.objects.all().delete()
        rows = [CashSourceTotal(source_id=sid, origin=origin, amount=tot)
                for (sid, origin), tot in _totals_from_rows().items() if tot]
        CashSourceTotal.objects.bulk_create(rows)
    return len(rows)


def check_totals():
    """Compare the stored totals with the real rows. Returns a list of (source_id, origin, stored, real) that differ."""
    from app.models import CashSourceTotal
    stored = {(sid, origin): tot for sid, origin, tot in CashSourceTotal.objects.values_list('source_id', 'origin', 'amount')}
    real = _totals_from_rows()
    bad = []
    for key in set(stored) | set(real):
        a, b = stored.get(key, ZERO), real.get(key, ZERO)
        if a != b:
            bad.append((key[0], key[1], a, b))
    return bad


def own_cash_by_source(children=True, parent_due=True):
    """{source_id: cash share}: recorded shares when the snapshot exists, else the old recalculation;
    plus the parent <-> child money (ParentDue). children=False / parent_due=False: naya tareeqa (cash_split) -
    child ka cash pocket mein hai aur parent <-> child asli transfer hai."""
    out = _recorded_own() if shares_ready() else _legacy_own()
    if parent_due:
        _add_parent_due(out)
    if not children:
        from app.models import IncomeSource
        parent_of = dict(IncomeSource.objects.values_list('id', 'parent_id'))
        parts = out.pop('_parts', None)
        out = root_only(out, parent_of)
        if parts is not None:
            out['_parts'] = {sid: pp for sid, pp in parts.items() if parent_of.get(sid) is None}
    return out


def _legacy_own():
    """{source_id: cash share} recalculated from the business records (see the module doc). Used before the
    snapshot exists and by backfill_cash_shares to write it. Parent-due money is NOT in here."""
    from collections import defaultdict
    from app.models import (IncomeEntry, IncomeSource, IncomeSourceCategory, ParentDue, PurchaseItem,
                            SavingEntry, ServiceIncome, ServicePayment)
    from app.utils import income_sales_link
    from app.utils.income_parent_due import child_source_for

    out = {}
    linked = {s.id: s for s in IncomeSource.objects.filter(link_type__in=('sales', 'category'))}

    for sid, net in (IncomeEntry.objects.filter(cash_tracked=True).exclude(source_id__in=list(linked))
                     .order_by().values_list('source_id').annotate(n=_sum('cash_net'))):
        _add(out, sid, net, 'entries')
    for sid, kind, tot in SavingEntry.objects.filter(cash_tracked=True).order_by().values_list('source_id', 'kind').annotate(t=_sum('amount')):
        _add(out, sid, -tot if kind == 'in' else tot, 'saving')
    for sid, tot in ServicePayment.objects.order_by().values_list('service__source_id').annotate(t=_sum('amount')):
        _add(out, sid, tot, 'service')
    # The cost of a service is paid from the main cash when the service is saved
    for sid, tot in ServiceIncome.objects.order_by().values_list('source_id').annotate(t=_sum('cost')):
        _add(out, sid, -tot, 'service_cost')

    cats = defaultdict(list)
    for sid, cid in IncomeSourceCategory.objects.values_list('source_id', 'category_id'):
        cats[sid].append(cid)
    for sid, src in linked.items():
        if src.is_category_linked:
            figures = income_sales_link.sales_daily(_FAR_PAST, _FAR_FUTURE, None, 'cogs', cats.get(sid, []))
            baqi = income_sales_link.customer_baqi_map(None, cats.get(sid, []))
        else:
            figures = income_sales_link.sales_daily(_FAR_PAST, _FAR_FUTURE, src.link_warehouse_id, 'cogs')
            baqi = income_sales_link.customer_baqi_map(src.link_warehouse_id)
        # Only the money really received is in the main cash: sale total minus what customers still owe (udhaar)
        _add(out, sid, sum((inc for inc, _e in figures.values()), ZERO) - sum(baqi.values(), ZERO), 'sales')

    # Purchase cash (cash_used) is shared between the items of the bill by their amount
    items = (PurchaseItem.objects.filter(purchase__cash_used__gt=0)
             .values_list('purchase_id', 'purchase__cash_used', 'purchase__warehouse_id', 'product_id',
                          'product__category_id', 'total_amt'))
    by_bill, cache = defaultdict(list), {}
    for pid, cash, wh, prod, cat, amt in items:
        by_bill[pid].append((cash, wh, prod, cat, amt))
    for lines in by_bill.values():
        bill_total = sum((Decimal(a or 0) for *_x, a in lines), ZERO)
        if bill_total <= 0:
            continue
        for cash, wh, prod, cat, amt in lines:
            key = (cat, wh)
            if key not in cache:
                from types import SimpleNamespace
                src = child_source_for(SimpleNamespace(category_id=cat), wh)
                cache[key] = src.id if src else None
            _add(out, cache[key], -(Decimal(cash) * Decimal(amt or 0) / bill_total), 'purchase')

    return out


def _add_parent_due(out):
    """Parent <-> child money (a memo ledger, main cash does not change): use = parent -> child, repay = back."""
    from app.models import IncomeSource, ParentDue

    parent_of = dict(IncomeSource.objects.values_list('id', 'parent_id'))
    for sid, kind, amount in (ParentDue.objects.order_by().values_list('source_id', 'kind')
                              .annotate(t=_sum('amount'))):          # one grouped query, not a row per entry
        pid = parent_of.get(sid)
        sign = 1 if kind == 'use' else -1
        _add(out, sid, sign * amount, 'due_in' if kind == 'use' else 'repay_out')
        _add(out, pid, -sign * amount, 'due_out' if kind == 'use' else 'repay_in')


def backfill_shares(force=False):
    """(Step 8 ke baad: sirf root sources ka snapshot, aur child_moved nishan barqarar.) Take the opening snapshot: write today's recalculated per-source cash (without parent-due money) as
    CashSourceShare rows (txn empty, one row per source and origin) plus the marker row. Returns the number
    of rows written, or None when the snapshot already exists (use force=True to take it again - this
    deletes every saved share first, because the new snapshot already contains them)."""
    from django.db import transaction
    from app.models import CashSourceShare

    with transaction.atomic():
        if shares_ready() and not force:
            return None
        from app.utils.child_cash_migration import MARKER_ORIGIN
        moved = CashSourceShare.objects.filter(origin=MARKER_ORIGIN).exists()     # Step 8 ho chuka?
        CashSourceShare.objects.all()._raw_delete(CashSourceShare.objects.db)   # no per-row signals; totals rebuilt below
        out = _legacy_own()
        parts = out.pop('_parts', {})
        if moved:                          # child ka cash ab pocket mein hai: snapshot sirf root sources ka
            parent_of = dict(_all_parents())
            parts = {sid: pp for sid, pp in parts.items() if parent_of.get(sid) is None}
        rows = [CashSourceShare(source_id=sid, origin=origin, amount=amount)
                for sid, pp in parts.items() for origin, amount in pp.items() if amount]
        rows.append(CashSourceShare(source=None, origin='marker', amount=ZERO))
        if moved:                          # muntaqili ka nishan barqarar rakho (dobara apply na ho)
            rows.append(CashSourceShare(source=None, origin=MARKER_ORIGIN, amount=ZERO))
        CashSourceShare.objects.bulk_create(rows)
        rebuild_totals()
        return len(rows) - 1 - (1 if moved else 0)


def _all_parents():
    from app.models import IncomeSource
    return IncomeSource.objects.values_list('id', 'parent_id')


def _sum(field):
    from django.db.models import Sum
    return Sum(field)


def cash_split():
    """Full split from the database: build_split(main cash, own, parents)."""
    from app.models import CashBalance, IncomeSource

    cb = CashBalance.objects.first()
    parent_of = dict(IncomeSource.objects.values_list('id', 'parent_id'))
    own = own_cash_by_source(children=False, parent_due=False)
    parts = own.pop('_parts', {})
    res = build_split(cb.balance if cb else ZERO, own, parent_of)
    res['parts'] = {sid: [(LABELS.get(k, k), v) for k, v in pp.items() if v]
                    for sid, pp in parts.items()}
    res['recorded'] = shares_ready()          # False = old recalculation (backfill_cash_shares not run yet)
    return res


# ----------------------------------------------------------------------------- Common cash: kahan se aya
def common_breakdown(common_total, type_filter=None, limit=200):
    """Explain the Common cash: every CashTransaction's part that no source took (signed, + in / - out),
    grouped by transaction type, plus the newest such entries.

    Returns {'groups': [{'type','label','count','total'}], 'rows': [...], 'rows_total': n,
             'explained': sum of groups, 'other': common_total - explained, 'common': common_total}.
    'other' = the part of Common that has no cash entry behind it (opening snapshot written by
    backfill_cash_shares, parent <-> child ledger, older adjustments). Groups + other always = Common."""
    from collections import defaultdict
    from django.db.models import Sum
    from app.models import CashSourceShare, CashTransaction
    from app.utils.cash_source import signed

    labels = dict(CashTransaction.TRANSACTION_TYPES)
    shared = {tid: tot for tid, tot in
              CashSourceShare.objects.filter(txn__isnull=False).order_by().values_list('txn_id')
              .annotate(t=Sum('amount'))}
    groups = defaultdict(lambda: {'count': 0, 'total': ZERO})
    rows = []
    for tid, ttype, amount, when, desc, method in (CashTransaction.objects.order_by('-date', '-id')
            .values_list('id', 'transaction_type', 'amount', 'date', 'description', 'payment_method')):
        rest = signed(ttype, amount or 0) - (shared.get(tid) or ZERO)
        if not rest:
            continue
        g = groups[ttype]
        g['count'] += 1
        g['total'] += rest
        if (not type_filter or type_filter == ttype) and len(rows) < limit:
            rows.append({'id': tid, 'type': ttype, 'label': labels.get(ttype, ttype), 'date': when,
                         'description': desc, 'method': method, 'amount': rest})
    out_groups = sorted(({'type': t, 'label': labels.get(t, t), **v} for t, v in groups.items()),
                        key=lambda x: abs(x['total']), reverse=True)
    explained = sum((g['total'] for g in out_groups), ZERO)
    common = Decimal(common_total or 0)
    return {'groups': out_groups, 'rows': rows, 'explained': explained,
            'other': common - explained, 'common': common,
            'rows_shown': len(rows), 'type_filter': type_filter or ''}
