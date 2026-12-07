"""Step 8 - purane data ki muntaqili: main cash mein jo hissa child sources ka hai use unke apne pockets mein le jana.

Yeh file PURE hai (Django ke baghair test hoti hai): sirf hisaab banati hai, database nahi chhoo-ti.
Database wala kaam management command `move_child_cash_to_pockets` karta hai.

Qaide:
  * Har child (jis ka parent ho) ka maujooda hissa `own` mein aata hai (purana hisaab, parent-due samet).
  * Positive hissa -> main cash se minus, child pocket plus (origin 'opening').
  * Negative hissa -> pocket 0 (faisla D6); farq ki alag list, aap khud faisla karein. Main cash is par nahi badalta.
  * Hamesha: main_baad + sab pockets (naye) == main_pehle  (kul cash nahi badalta).
  * Agar kul muntaqil hone wali raqam main cash se zyada ho to main minus mein chala jata - aise mein apply nahi hota.
"""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

ZERO = Decimal('0')
CENT = Decimal('0.01')
MARKER_ORIGIN = 'child_moved'          # CashSourceShare marker (source=None) - dobara apply na ho


def _d(value):
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def plan_moves(main_cash, own, parent_of):
    """own: {source_id: maujooda hissa (sirf sources ke ids; '_parts' jaisi keys chhor di jati hain)};
    parent_of: {source_id: parent_id ya None}.

    Returns {'moves': {child_id: positive amount}, 'negatives': {child_id: amount (minus)}, 'zero': [child_ids],
             'total_moved', 'main_before', 'main_after', 'pockets_after': {child_id: amount}, 'ok', 'problem'}.
    Sirf child sources (parent_of[sid] is not None) ginay jate hain; root sources ka hissa main cash mein hi rehta hai."""
    main_before = _d(main_cash)
    moves, negatives, zero = {}, {}, []
    for sid, parent_id in parent_of.items():
        if parent_id is None:
            continue
        val = _d(own.get(sid, ZERO))
        if val > ZERO:
            moves[sid] = val
        elif val < ZERO:
            negatives[sid] = val
        else:
            zero.append(sid)
    total = sum(moves.values(), ZERO)
    main_after = main_before - total
    ok, problem = True, ''
    if main_after < ZERO:
        ok = False
        problem = ('Muntaqil hone wali raqam (Rs. %s) Main Cash (Rs. %s) se zyada hai - Main Cash minus ho jata. '
                   'Pehle hisaab ki wajah dekhein.' % ('{:,.2f}'.format(total), '{:,.2f}'.format(main_before)))
    pockets = dict(moves)
    for sid in list(negatives) + zero:
        pockets[sid] = ZERO
    return {'moves': moves, 'negatives': negatives, 'zero': zero, 'total_moved': total,
            'main_before': main_before, 'main_after': main_after, 'pockets_after': pockets,
            'ok': ok, 'problem': problem}


def totals_conserved(plan):
    """Pure check: main_baad + sab pockets == main_pehle (paisa-paisa)."""
    return plan['main_after'] + sum(plan['pockets_after'].values(), ZERO) == plan['main_before']


def classify_due_rows(rows, cutoff=None):
    """Purane / naye ParentDue memo rows alag karo.

    rows: [(id, kind, amount, cash_moved, created_at)]. Jo rows cash_moved=True hain wo asli transfer hain - unka
    asar pocket / main cash mein pehle hi aa chuka, isliye migration ke hisaab mein nahi ginay jate.
    cash_moved=False rows: agar cutoff diya ho aur row cutoff ke baad bani ho to woh NAYE tareeqe ka memo hai
    (paisa seedha main cash se kata, child ka hissa kabhi bana hi nahi) - woh bhi nahi ginay jate.
    Baqi (cutoff se pehle ya cutoff None) PURANE memo hain - inhi ka asar purane hissay mein tha.

    Returns (legacy_ids, ignored_new_ids, ignored_real_ids)."""
    legacy, new_memo, real = [], [], []
    for rid, _kind, _amount, cash_moved, created_at in rows:
        if cash_moved:
            real.append(rid)
        elif cutoff is not None and created_at is not None and _naive(created_at) >= _naive(cutoff):
            new_memo.append(rid)
        else:
            legacy.append(rid)
    return legacy, new_memo, real


def _naive(dt):
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.replace(tzinfo=None)
    return datetime(dt.year, dt.month, dt.day)


def earliest(*values):
    """Pure. Diye hue datetimes mein sab se purana (None chhor kar); sab None hon to None."""
    vals = [_naive(v) for v in values if v is not None]
    return min(vals) if vals else None


def describe_check(plan, names):
    """Pure. --check ke liye text lines. names: {source_id: naam}."""
    def nm(sid):
        return names.get(sid, 'source %s' % sid)

    def money(v):
        return '{:,.2f}'.format(v)

    lines = ['Child sources ka maujooda cash hissa (Main Cash mein):']
    for sid, v in sorted(plan['moves'].items(), key=lambda x: nm(x[0]).lower()):
        lines.append('  %-30s Rs. %s  -> pocket mein jayega' % (nm(sid), money(v)))
    for sid in plan['zero']:
        lines.append('  %-30s Rs. 0.00  (kuch nahi)' % nm(sid))
    if plan['negatives']:
        lines.append('')
        lines.append('NEGATIVE hissa (D6: pocket 0 rakha jayega, aap khud faisla karein):')
        for sid, v in sorted(plan['negatives'].items(), key=lambda x: nm(x[0]).lower()):
            lines.append('  %-30s Rs. %s' % (nm(sid), money(v)))
    lines.append('')
    lines.append('Main Cash pehle : Rs. %s' % money(plan['main_before']))
    lines.append('Child pockets mein jayega: Rs. %s' % money(plan['total_moved']))
    lines.append('Main Cash baad  : Rs. %s' % money(plan['main_after']))
    lines.append('Main baad + sab pockets = Rs. %s (pehle wala Main Cash: Rs. %s)'
                 % (money(plan['main_after'] + sum(plan['pockets_after'].values(), ZERO)), money(plan['main_before'])))
    if not plan['ok']:
        lines.append('')
        lines.append('MASLA: ' + plan['problem'])
    return lines


# ----------------------------------------------------------------------------- database part
def already_applied():
    """True agar muntaqili pehle ho chuki (marker row maujood). Dobara chalane par kuch double nahi hota."""
    from app.models import CashSourceShare
    return CashSourceShare.objects.filter(origin=MARKER_ORIGIN).exists()


def auto_cutoff():
    """Naye tareeqe ka sab se pehla nishan: pehli (opening ke ilawa) pocket entry ya pehli asli ParentDue wapsi.
    Is waqt ke baad bani memo ParentDue rows naye tareeqe ki samjhi jati hain. Koi nishan na ho to None."""
    from app.models import ParentDue, SourceCashTransaction
    first_pocket = (SourceCashTransaction.objects.exclude(origin='opening').order_by('date')
                    .values_list('date', flat=True).first())
    first_real_due = (ParentDue.objects.filter(cash_moved=True).order_by('created_at')
                      .values_list('created_at', flat=True).first())
    return earliest(first_pocket, first_real_due)


def legacy_child_own(cutoff=None):
    """{source_id: purana hissa, '_parts': {...}} - sirf child sources ke liye.

    = CashSourceShare/Total mein saved child hissay (sab purane hain, naya code child ka hissa likhta hi nahi)
    + purane memo ParentDue rows (use: child +, wapsi: child -). Asli transfer rows (cash_moved) aur cutoff ke baad
    ke memo rows nahi ginay jate. Returns (own, info) - info mein rows ki ginti aur ignore hue rows."""
    from app.models import IncomeSource, ParentDue
    from app.utils.income_cash_split import _add, _recorded_own

    parent_of = dict(IncomeSource.objects.values_list('id', 'parent_id'))
    out = _recorded_own()
    rows = list(ParentDue.objects.values_list('id', 'kind', 'amount', 'cash_moved', 'created_at', 'source_id'))
    legacy_ids, new_memo, real = classify_due_rows([r[:5] for r in rows], cutoff)
    legacy_set = set(legacy_ids)
    for rid, kind, amount, _cm, _ca, sid in rows:
        if rid not in legacy_set:
            continue
        pid = parent_of.get(sid)
        sign = 1 if kind == 'use' else -1
        _add(out, sid, sign * amount, 'due_in' if kind == 'use' else 'repay_out')
        if pid is not None and parent_of.get(pid) is not None:     # parent khud child ho to uska hissa bhi
            _add(out, pid, -sign * amount, 'due_out' if kind == 'use' else 'repay_in')
    parts = out.pop('_parts', {})
    kids = {sid for sid, pid in parent_of.items() if pid is not None}
    own = {sid: v for sid, v in out.items() if sid in kids}
    own['_parts'] = {sid: pp for sid, pp in parts.items() if sid in kids}
    info = {'legacy_due': len(legacy_ids), 'new_memo_due': len(new_memo), 'real_due': len(real), 'cutoff': cutoff}
    return own, info


def build_plan(cutoff=None):
    """Maujooda database se plan: (plan, own, info, names)."""
    from app.models import CashBalance, IncomeSource
    parent_of = dict(IncomeSource.objects.values_list('id', 'parent_id'))
    names = dict(IncomeSource.objects.values_list('id', 'name'))
    own, info = legacy_child_own(cutoff)
    cb = CashBalance.objects.first()
    plan = plan_moves(cb.balance if cb else ZERO, {k: v for k, v in own.items() if k != '_parts'}, parent_of)
    return plan, own, info, names


def apply_plan(cutoff=None, user=None):
    """Poori muntaqili ek transaction.atomic mein. Returns plan (dict). Kisi bhi galti par sab wapas.
    ValueError: pehle ho chuki / snapshot nahi / Main Cash minus hota ho / total na milay."""
    from django.db import transaction
    from app.models import CashBalance, CashSourceShare, CashSourceTotal, CashTransaction, SourceCash
    from app.utils import source_cash
    from app.utils.income_cash_split import shares_ready

    with transaction.atomic():
        if already_applied():
            raise ValueError('Muntaqili pehle ho chuki hai - dobara nahi chalegi.')
        if not shares_ready():
            raise ValueError('Pehle `python manage.py backfill_cash_shares` chalayen (opening snapshot nahi bana).')
        balance_obj, _ = CashBalance.objects.select_for_update().get_or_create(id=1)
        total_before = balance_obj.balance + source_cash.total_pockets()
        plan, _own, _info, names = build_plan(cutoff)
        if not plan['ok']:
            raise ValueError(plan['problem'])
        if not totals_conserved(plan):
            raise ValueError('Hisaab nahi mil raha (main baad + pockets != main pehle).')

        for sid in sorted(plan['moves'], key=lambda s: names.get(s, '').lower()):
            amt = plan['moves'][sid]
            text = 'Child cash alag kiya: %s' % names.get(sid, sid)
            balance_obj.balance -= amt
            balance_obj.updated_by = user
            balance_obj.save()
            txn = CashTransaction.objects.create(
                amount=amt, transaction_type='transfer', payment_method='cash', description=text,
                debit=0, credit=amt, balance=balance_obj.balance, created_by=user)
            source_cash.post(sid, amt, True, user, text, 'opening', cash_txn=txn)
        for sid in plan['negatives'].keys() | set(plan['zero']):          # D6: pocket 0 (agar nahi tha to banao)
            SourceCash.objects.get_or_create(source_id=sid)

        # Child ke purane hissay ab pocket mein hain: unki rows hata do (raw delete - signal totals na chheray)
        kid_ids = set(plan['moves']) | set(plan['negatives']) | set(plan['zero'])
        CashSourceShare.objects.filter(source_id__in=kid_ids)._raw_delete(CashSourceShare.objects.db)
        CashSourceTotal.objects.filter(source_id__in=kid_ids).delete()
        CashSourceShare.objects.create(source=None, origin=MARKER_ORIGIN, amount=ZERO)   # dobara na chale

        balance_obj.refresh_from_db()
        if balance_obj.balance + source_cash.total_pockets() != total_before:
            raise ValueError('Kul cash badal gaya - sab wapas kiya gaya.')     # atomic rollback
    return plan
