"""Child source ka apna cash (pocket) - Step 1: sirf buniyad, abhi koi screen ya cash harkat isay istemal nahi karti.

Main Cash (CashBalance) sirf parent ka paisa rakhega; har CHILD source ka apna paisa aur apna profit yahan
(SourceCash + SourceCashTransaction) rehta hai. Root source aur Common ka paisa Main Cash mein hi rehta hai.

Paisa badalne ka sirf EK raasta: post(). Wo balance atomic badalta hai, ledger row likhta hai, aur jab cash
kam ho to ValidationError deta hai (faisla D1: kam paise par roko, minus nahi).

next_balance() / LABELS pure hain (Django ke baghair test hote hain); baqi helpers database use karte hain.
"""
from decimal import Decimal, InvalidOperation

ZERO = Decimal('0')
CENT = Decimal('0.01')

# origin tags (SourceCashTransaction.origin) - kuch aage ke steps mein istemal honge
LABELS = {
    'entries': 'Daily entry se (income - kharcha)',
    'sales': 'Customers se mile paise (bikri)',
    'sale_refund': 'Sale wapas hui (paise lauta diye)',
    'service': 'Service se mile paise',
    'service_cost': 'Service ka kharcha',
    'purchase': 'Maal kharidne mein lage paise',
    'saving': 'Saving (jama - nikala)',
    'due_repay': 'Parent ko paisa wapas kiya',
    'due_use': 'Parent ne cash diya',
    'loan_in': 'Udhaar liya',
    'loan_out': 'Udhaar diya',
    'loan_repay_in': 'Udhaar ki wapsi mili',
    'loan_repay_out': 'Udhaar wapas kiya',
    'opening': 'Pehle ka hisaab (muntaqili)',
    'adjust': 'Durusti',
}


def money(value):
    """Decimal paisa tak (2 digit). Galat qeemat par ValueError."""
    try:
        return Decimal(str(value)).quantize(CENT)
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError('Raqam durust nahi.')


def next_balance(balance, amount, to_cash):
    """Naya balance: to_cash=True cash aaya (+), False cash gaya (-). Minus hota ho to ValueError('insufficient')."""
    balance, amount = money(balance), money(amount)
    if amount <= ZERO:
        raise ValueError('Raqam zero se zyada honi chahiye.')
    new = balance + amount if to_cash else balance - amount
    if new < ZERO:
        raise ValueError('insufficient')
    return new


def repay_amount(repayable, pocket, owed):
    """Pure. Auto wapsi ki raqam (D2): wapsi ke qabil, child ke pocket ke paise aur baqi dena - teeno mein se kam.
    Pocket kam ho to sirf utni; baqi dena ParentDue mein baqi rehta hai (agli koshish par poora)."""
    vals = [money(max(Decimal(str(v or 0)), ZERO)) for v in (repayable, pocket, owed)]
    return min(vals)


def repay_destination(parent_has_parent):
    """Pure. Wapsi kahan jaye (D3): parent khud child ho to uske pocket mein, warna main cash mein."""
    return 'pocket' if parent_has_parent else 'main'


def entry_moves(income, expense, parent_paid=False, reverse=False):
    """Pure. Daily entry ke cash harkat: [(amount, to_cash, uses_source)], sirf amount > 0.
    uses_source=True: harkat source ke apne cash ki hai (child ka pocket); False: seedha main cash (parent ka paisa).
    Aam entry: sirf (income - kharcha) ka farq, source ke cash mein. 'Parent ke paise se' kharcha (parent_paid):
    income child ke pocket mein, kharcha main cash se. reverse=True: entry delete - sab ulta."""
    inc, exp = money(income or 0), money(expense or 0)
    if parent_paid:
        out = []
        if inc > ZERO:
            out.append((inc, True, True))
        if exp > ZERO:
            out.append((exp, False, False))
        if reverse:                       # kharcha main mein wapas pehle, phir income pocket se nikalo
            out = [(a, not t, u) for a, t, u in reversed(out)]
        return out
    net = inc - exp
    if net == ZERO:
        return []
    to_cash = net > ZERO
    return [(abs(net), (not to_cash) if reverse else to_cash, True)]


def error_text(exc):
    """Exception ka saaf text: ValidationError ho to uske messages (['...'] nahi), warna str()."""
    msgs = getattr(exc, 'messages', None)
    return ' '.join(msgs) if msgs else str(exc)


TRANSFER_ORIGINS = {
    'loan': ('loan_out', 'loan_in'),                    # udhaar: dene wale ki taraf / lene wale ki taraf
    'loan_repay': ('loan_repay_out', 'loan_repay_in'),  # wapsi: borrower ki taraf / lender ki taraf
    'adjust': ('adjust', 'adjust'),                     # galti theek karna (delete par ulta transfer)
}


def transfer_origins(kind):
    """Pure. ('from' taraf ka origin, 'to' taraf ka origin). kind: 'loan' (udhaar) ya 'loan_repay' (wapsi)."""
    if kind not in TRANSFER_ORIGINS:
        raise ValueError('Galat transfer kind: %r' % (kind,))
    return TRANSFER_ORIGINS[kind]


def transfer_route(from_is_child, to_is_child):
    """Pure. Paisa kahan se kahan hilta hai (Step 11):
    'child_child' = sirf pocket ledger; 'child_root' = child pocket se main cash (root ke hissay mein);
    'root_child' = main cash (root ke hissay) se child pocket; 'root_root' = main cash ka total nahi badalta, sirf hissay."""
    return '%s_%s' % ('child' if from_is_child else 'root', 'child' if to_is_child else 'root')


def give_check(available, amount):
    """Pure. D9: dene wale ke cash mein paisa kafi hai? Returns None (theek) ya 'insufficient'."""
    try:
        next_balance(available, amount, False)
    except ValueError as exc:
        if str(exc) == 'insufficient':
            return 'insufficient'
        raise
    return None


# ----------------------------------------------------------------------------- database part
def is_child(source_id):
    """True agar yeh income source kisi parent ke neeche hai (sirf child ka apna pocket hota hai)."""
    from app.models import IncomeSource
    return bool(source_id) and IncomeSource.objects.filter(pk=source_id, parent__isnull=False).exists()


def child_ids():
    """Tamam child sources ke ids (set)."""
    from app.models import IncomeSource
    return set(IncomeSource.objects.filter(parent__isnull=False).values_list('id', flat=True))


def children_among(ids):
    """Di gayi ids mein se jo child sources hain (set) - sirf unhi ke liye query (update_balance ke liye sasta)."""
    from app.models import IncomeSource
    ids = [i for i in (ids or ()) if i]
    if not ids:
        return set()
    return set(IncomeSource.objects.filter(pk__in=ids, parent__isnull=False).values_list('id', flat=True))


def pocket_balance(source_id):
    """Is child ke cash mein abhi kitna paisa hai (pocket na ho to 0)."""
    from app.models import SourceCash
    row = SourceCash.objects.filter(source_id=source_id).first()
    return row.balance if row else ZERO


def total_pockets():
    """Sab child pockets ka jor (Kul dukaan cash = Main Cash + yeh)."""
    from django.db.models import Sum
    from app.models import SourceCash
    return SourceCash.objects.aggregate(t=Sum('balance'))['t'] or ZERO


def ledger(source_id, limit=50):
    """Is child pocket ki aakhri `limit` entries (nayi pehle)."""
    from app.models import SourceCashTransaction
    return list(SourceCashTransaction.objects.filter(source_id=source_id)
                .select_related('created_by')[:limit])


def pockets_overview():
    """Sab child sources ke pockets: [{'source', 'balance'}] (naam ke hisaab se). Jin ka pocket abhi bana hi nahi
    unka balance 0 hai - woh bhi list mein aate hain taake dashboard par har child nazar aaye."""
    from app.models import IncomeSource, SourceCash
    bal = dict(SourceCash.objects.values_list('source_id', 'balance'))
    kids = IncomeSource.objects.filter(parent__isnull=False).order_by('name')
    return [{'source': k, 'balance': bal.get(k.id, ZERO)} for k in kids]


def ledger_rows(source_id, limit=50):
    """Pocket ledger page ke liye: [{'date','direction','amount','balance_after','label','description','by'}]."""
    return [{'date': t.date, 'direction': t.direction, 'amount': t.amount, 'balance_after': t.balance_after,
             'label': LABELS.get(t.origin, t.origin), 'description': t.description,
             'by': t.created_by.get_username() if t.created_by_id else ''}
            for t in ledger(source_id, limit)]


def post(source_id, amount, to_cash, user=None, text='', origin='adjust', sale=None, purchase=None, cash_txn=None):
    """Child pocket mein paisa laao (to_cash=True) ya nikalo (False). Ledger row wapas deta hai (amount 0 ho to None).

    Sirf child source ka pocket hota hai. Cash kam ho to ValidationError (kuch save nahi hota). Sab ek
    transaction.atomic mein; balance row lock ho kar badalti hai."""
    from django.core.exceptions import ValidationError
    from django.db import transaction
    from app.models import IncomeSource, SourceCash, SourceCashTransaction

    try:
        amount = money(amount)
    except ValueError as exc:
        raise ValidationError(str(exc))
    if amount == ZERO:
        return None
    with transaction.atomic():
        source = IncomeSource.objects.filter(pk=source_id).first()
        if source is None:
            raise ValidationError('Source nahi mila.')
        if source.parent_id is None:
            raise ValidationError('"%s" child source nahi hai - uska paisa Main Cash mein rehta hai.' % source.name)
        SourceCash.objects.get_or_create(source_id=source_id)
        pocket = SourceCash.objects.select_for_update().get(source_id=source_id)
        try:
            new = next_balance(pocket.balance, amount, to_cash)
        except ValueError as exc:
            if str(exc) == 'insufficient':
                raise ValidationError('"%s" ke cash mein Rs. %s hi hain, Rs. %s nahi nikal sakte.'
                                      % (source.name, '{:,.2f}'.format(pocket.balance), '{:,.2f}'.format(amount)))
            raise ValidationError(str(exc))
        pocket.balance = new
        pocket.save(update_fields=['balance', 'updated_at'])
        return SourceCashTransaction.objects.create(
            source_id=source_id, direction='in' if to_cash else 'out', amount=amount, balance_after=new,
            origin=(origin or 'adjust')[:20], description=(text or '')[:255], sale=sale, purchase=purchase,
            cash_txn=cash_txn, created_by=user)


def child_pays_parent(source, amount, user=None, text='', pocket_origin='due_repay', parent_origin='due_repay'):
    """Asli transfer: child ke pocket se nikal kar parent ke cash mein (D3: parent child ho to uske pocket mein,
    warna main cash mein). Child ke pocket mein kam ho to ValidationError (kuch nahi badalta - caller ka atomic)."""
    from django.db import transaction
    from app.models import CashBalance
    amount = money(amount)
    if amount <= ZERO:
        return
    with transaction.atomic():
        post(source.id, amount, False, user, text, pocket_origin)
        parent = source.parent
        if repay_destination(bool(parent.parent_id)) == 'pocket':
            post(parent.id, amount, True, user, text, parent_origin)
        else:                                       # root parent: Main Cash mein, aur parent source ke hissay mein wapas
            CashBalance.update_balance(amount, 'deposit', user=user, description=text, shares={parent.id: amount},
                                       origin='adjust' if parent_origin == 'adjust' else 'repay_in')


def parent_gives_child(source, amount, user=None, text='', pocket_origin='due_use', parent_origin='due_use'):
    """Asli transfer: parent ke cash (main cash, ya parent child ho to uska pocket) se child ke pocket mein."""
    from django.db import transaction
    from app.models import CashBalance
    amount = money(amount)
    if amount <= ZERO:
        return
    with transaction.atomic():
        parent = source.parent
        if repay_destination(bool(parent.parent_id)) == 'pocket':
            post(parent.id, amount, False, user, text, parent_origin)
        else:                                       # root parent: Main Cash se, aur parent source ke hissay se
            CashBalance.update_balance(amount, 'withdraw', user=user, description=text, shares={parent.id: amount},
                                       origin='adjust' if parent_origin == 'adjust' else 'due_out')
        post(source.id, amount, True, user, text, pocket_origin)


def root_cash(source_id):
    """Root source ka cash (Main Cash mein uska hissa, CashSourceShare ke mutabiq). Child ke liye pocket_balance()."""
    from app.utils.income_cash_split import own_cash_by_source
    own = own_cash_by_source(children=False, parent_due=False)
    return Decimal(str(own.get(source_id, ZERO) or ZERO))


def source_cash_balance(source_id):
    """Kisi bhi source ka apna cash: child ka pocket, root ka Main Cash mein hissa."""
    return pocket_balance(source_id) if is_child(source_id) else root_cash(source_id)


def transfer_cash(from_source_id, to_source_id, amount, user=None, text='', kind='loan'):
    """Asli cash transfer kisi bhi do alag sources ke beech (udhaar / wapsi). Sab ek transaction.atomic mein:
    koi bhi hissa fail ho to kuch nahi badalta. Dene wale (from) ke cash mein kam ho to ValidationError (D9).

      child -> child : dono pockets (ledger rows)
      child -> root  : child pocket out, Main Cash deposit (root ka hissa +)
      root  -> child : Main Cash withdraw (root ka hissa -), child pocket in
      root  -> root  : Main Cash ka total nahi badalta, sirf dono ke hissay (CashSourceShare, txn khali)

    kind 'loan' (udhaar diya / liya), 'loan_repay' (wapsi) ya 'adjust' (delete par ulta) - ledger ke origin tay karta hai (LABELS)."""
    from django.core.exceptions import ValidationError
    from django.db import transaction
    from app.models import CashBalance, CashSourceShare, IncomeSource
    from app.utils.cash_source import add_to_total

    try:
        amount = money(amount)
    except ValueError as exc:
        raise ValidationError(str(exc))
    if amount <= ZERO:
        raise ValidationError('Raqam zero se zyada honi chahiye.')
    if not from_source_id or not to_source_id or from_source_id == to_source_id:
        raise ValidationError('Do alag sources chunein.')
    out_tag, in_tag = transfer_origins(kind)
    with transaction.atomic():
        names = dict(IncomeSource.objects.filter(pk__in=[from_source_id, to_source_id]).values_list('id', 'name'))
        if len(names) != 2:
            raise ValidationError('Source nahi mila.')
        from_child, to_child = is_child(from_source_id), is_child(to_source_id)
        route = transfer_route(from_child, to_child)
        if not from_child:                                          # root dene wala: uske hissay mein paisa kafi ho
            have = root_cash(from_source_id)
            if give_check(have, amount):
                raise ValidationError('"%s" ke cash mein Rs. %s hi hain, Rs. %s nahi nikal sakte.'
                                      % (names[from_source_id], '{:,.2f}'.format(have), '{:,.2f}'.format(amount)))
        if route == 'child_child':
            post(from_source_id, amount, False, user, text, out_tag)
            post(to_source_id, amount, True, user, text, in_tag)
        elif route == 'child_root':
            post(from_source_id, amount, False, user, text, out_tag)
            CashBalance.update_balance(amount, 'deposit', user=user, description=text,
                                       shares={to_source_id: amount}, origin=in_tag)
        elif route == 'root_child':
            CashBalance.update_balance(amount, 'withdraw', user=user, description=text,
                                       shares={from_source_id: amount}, origin=out_tag)
            post(to_source_id, amount, True, user, text, in_tag)
        else:                                                       # root_root: sirf hissay badlo
            rows = [CashSourceShare(source_id=from_source_id, origin=out_tag, amount=-amount),
                    CashSourceShare(source_id=to_source_id, origin=in_tag, amount=amount)]
            CashSourceShare.objects.bulk_create(rows)
            for r in rows:
                add_to_total(r.source_id, r.origin, r.amount)
