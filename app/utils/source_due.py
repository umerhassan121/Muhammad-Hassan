"""Source-se-source udhaar (System 5) ka PURE hisaab - Django ke baghair test hota hai.

Rows: [(lender_id, borrower_id, kind, amount)], kind 'lend' (borrower ne liya) ya 'repay' (borrower ne wapas kiya).
Baqi dena (har lender -> borrower jore ka) = sum(lend) - sum(repay). Income / expense / profit se koi talluq nahi (D12).
Asli cash source_cash.transfer_cash() hilata hai; yahan sirf likha hua dena-lena.
"""
from decimal import Decimal, InvalidOperation

ZERO = Decimal('0')
CENT = Decimal('0.01')
LEND, REPAY = 'lend', 'repay'


def _m(value):
    try:
        return Decimal(str(value if value is not None else 0)).quantize(CENT)
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError('Raqam durust nahi.')


def signed(kind, amount):
    """lend +, repay -."""
    if kind not in (LEND, REPAY):
        raise ValueError('Galat kind: %r' % (kind,))
    amount = _m(amount)
    return amount if kind == LEND else -amount


def balance(rows):
    """{(lender, borrower): baqi dena} - sirf woh jore jin ka hisaab zero nahi."""
    out = {}
    for lender, borrower, kind, amount in rows:
        key = (lender, borrower)
        out[key] = out.get(key, ZERO) + signed(kind, amount)
    return {k: v for k, v in out.items() if v != ZERO}


def pair_balance(rows, lender, borrower):
    """Is jore ka baqi dena (borrower ne lender ko)."""
    return balance(r for r in rows if r[0] == lender and r[1] == borrower).get((lender, borrower), ZERO)


def owed_by(rows, source_id):
    """Is source ne doosron ko kitna dena hai: {lender_id: raqam} (sirf positive)."""
    return {l: v for (l, b), v in balance(rows).items() if b == source_id and v > ZERO}


def owed_to(rows, source_id):
    """Doosre is source ko kitna dein (wasool): {borrower_id: raqam} (sirf positive)."""
    return {b: v for (l, b), v in balance(rows).items() if l == source_id and v > ZERO}


def totals(rows):
    """(kul dena, kul wasool) - dono ek hi raqam hoti hain (har udhaar ek ka dena, doosre ka lena) - dashboard ke liye."""
    total = sum((v for v in balance(rows).values() if v > ZERO), ZERO)
    return total, total


def pair_error(lender_id, borrower_id, parent_of=None):
    """D8 / D13: udhaar ka jora durust hai? Galat ho to Roman Urdu message, theek ho to ''.
    parent_of = {source_id: parent_id or None}. Common (bina source) udhaar nahi de ya le sakta."""
    if not lender_id or not borrower_id:
        return 'Dono taraf koi source chunein (Common udhaar nahi de ya le sakta).'
    if lender_id == borrower_id:
        return 'Lene wala aur dene wala ek hi source nahi ho sakta.'
    parent_of = parent_of or {}
    if parent_of.get(borrower_id) == lender_id or parent_of.get(lender_id) == borrower_id:
        return 'Parent aur child ka paisa "Parent ka paisa" wale tab se likhein.'
    return ''


def repay_limit(owed, borrower_cash):
    """D10: wapsi ki had = min(baqi dena, lene wale (borrower) ke cash mein paisa). Minus nahi hoti."""
    return max(min(_m(owed), _m(borrower_cash)), ZERO)


def repay_error(amount, owed, borrower_cash, name='Is source'):
    """Wapsi ki raqam durust hai? Galat ho to Roman Urdu message, warna ''."""
    amount, owed, cash = _m(amount), _m(owed), _m(borrower_cash)
    if amount <= ZERO:
        return 'Raqam zero se zyada honi chahiye.'
    if amount > owed:
        return 'Sirf Rs. %s dena baqi hai.' % '{:,.2f}'.format(owed)
    if amount > cash:
        return '%s ke cash mein Rs. %s hi hain.' % (name, '{:,.2f}'.format(cash))
    return ''


def deletable(rows, index):
    """Galti theek karne ke liye rows[index] hatana: hatane ke baad us jore ka baqi dena zero se neeche na jaye
    (kisi bhi darmiyani mauqe par bhi nahi). Returns True/False. Rows tareekh ke hisaab se purani-pehle honi chahiye."""
    target = rows[index]
    pair = (target[0], target[1])
    running = ZERO
    for i, (lender, borrower, kind, amount) in enumerate(rows):
        if (lender, borrower) != pair or i == index:
            continue
        running += signed(kind, amount)
        if running < ZERO:
            return False
    return True


# ----------------------------------------------------------------------------- screens ke liye (Step 13, pure)
def summary(rows, source_id):
    """Source page ka Dena-Lena hisaab: {'owed_by': [(lender_id, raqam)], 'owed_by_total',
    'owed_to': [(borrower_id, raqam)], 'owed_to_total'} - bari raqam pehle."""
    by = sorted(owed_by(rows, source_id).items(), key=lambda kv: (-kv[1], kv[0]))
    to = sorted(owed_to(rows, source_id).items(), key=lambda kv: (-kv[1], kv[0]))
    return {'owed_by': by, 'owed_by_total': sum((v for _k, v in by), ZERO),
            'owed_to': to, 'owed_to_total': sum((v for _k, v in to), ZERO)}


def pairs(rows):
    """Dashboard ke liye: [(lender_id, borrower_id, baqi)] jin ka baqi > 0, bari raqam pehle."""
    out = [(l, b, v) for (l, b), v in balance(rows).items() if v > ZERO]
    out.sort(key=lambda t: (-t[2], t[0], t[1]))
    return out


def partners(source_id, all_ids, parent_of=None):
    """Is source ke saath udhaar-lena-dena kin sources se ho sakta hai (D8/D13): pair_error khali ho to theek."""
    return [i for i in all_ids if i != source_id and not pair_error(i, source_id, parent_of)]


def banner_lines(owed_by_total, owed_to_total):
    """Source page ke upar ka banner: sirf woh lines jin ki raqam zero se zyada ho (khali list = banner nahi)."""
    out = []
    if _m(owed_by_total) > ZERO:
        out.append('Doosre sources ko Rs. %s dena hai' % '{:,.2f}'.format(_m(owed_by_total)))
    if _m(owed_to_total) > ZERO:
        out.append('Doosron se Rs. %s lena hai' % '{:,.2f}'.format(_m(owed_to_total)))
    return out
