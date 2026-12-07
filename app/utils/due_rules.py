"""Wholesale Step 8: udhaar / due date / khata ke pure qaide (Django nahi chahiye).

  due_date_for(sale_date, credit_days)      invoice ki due date = sale_date + credit_days (credit_days 0 ho to None)
  days_late(due_date, today)                kitne din late (aaj due ho ya baad mein ho to 0)
  is_overdue(due_date, outstanding, today)  due_date guzar chuki aur raqam baqi?
  split_paid_at_billing(sales, direct, unattributed)   invoice par jo paid pehle se tha (advance) alag karna
  build_statement_lines(events, date_from, date_to)    running balance ke saath statement lines
"""
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal('0.01')
ZERO = Decimal('0.00')


def _d(v):
    return v if isinstance(v, Decimal) else Decimal(str(v or 0))


def _as_date(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    return v


def due_date_for(sale_date, credit_days):
    """sale_date + credit_days. credit_days 0 / khali / ghalat ho to None (koi due date nahi)."""
    try:
        days = int(credit_days or 0)
    except (TypeError, ValueError):
        return None
    base = _as_date(sale_date)
    if days <= 0 or base is None:
        return None
    return base + timedelta(days=days)


def days_late(due_date, today):
    """Kitne din late. Due date aaj ya aage ho (ya na ho) to 0."""
    due, today = _as_date(due_date), _as_date(today)
    if due is None or today is None or due >= today:
        return 0
    return (today - due).days


def is_overdue(due_date, outstanding, today):
    return _d(outstanding) > 0 and days_late(due_date, today) > 0


def split_paid_at_billing(sales, direct, unattributed):
    """Har invoice par 'bill banate waqt ki paid' (advance) alag karna.

    sales: [(sale_id, paid)] purane pehle. direct: {sale_id: payments jo seedhe is invoice par record hue}.
    unattributed: wo payments (kul) jo kisi invoice se nahi jude (FIFO se baante gaye).
    Return {sale_id: advance}. Unattributed payments purane invoices se pehle bhare jate hain
    (jaise customer_ledger_pay karta hai). Kul jama hamesha sum(paid) - sum(sab payments) rehta hai.
    """
    left = _d(unattributed)
    out = {}
    for sid, paid in sales:
        room = max(_d(paid) - _d(direct.get(sid, 0)), ZERO)
        take = min(room, left) if left > 0 else ZERO
        left -= take
        out[sid] = (room - take).quantize(CENT, ROUND_HALF_UP)
    return out


def build_statement_lines(events, date_from=None, date_to=None):
    """events: [{'date', 'kind', 'ref', 'text', 'debit', 'credit', 'order'}] (kisi bhi tarteeb mein).

    Return dict(opening, lines, total_debit, total_credit, closing). date_from se pehle ki sab entries
    'opening' mein jama hoti hain; date_to ke baad ki chhodi jati hain.
    """
    date_from, date_to = _as_date(date_from), _as_date(date_to)
    ordered = sorted(events, key=lambda e: (_as_date(e['date']), e.get('order', 0)))
    opening = ZERO
    lines = []
    run = None
    total_debit = total_credit = ZERO
    for e in ordered:
        d = _as_date(e['date'])
        debit, credit = _d(e.get('debit')), _d(e.get('credit'))
        if date_from and d < date_from:
            opening += debit - credit
            continue
        if date_to and d > date_to:
            continue
        if run is None:
            run = opening
        run += debit - credit
        total_debit += debit
        total_credit += credit
        lines.append({**e, 'date': d, 'debit': debit, 'credit': credit, 'balance': run})
    closing = opening + total_debit - total_credit
    return {'opening': opening, 'lines': lines, 'total_debit': total_debit,
            'total_credit': total_credit, 'closing': closing}
