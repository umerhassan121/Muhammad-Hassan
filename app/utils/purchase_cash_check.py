"""Purchase: "cash used" ki hadd. Pure function (Django ke baghair test hota hai).

Pehle sirf cash_used <= paid dekha jata tha (aur woh bhi sirf cash / mixed me). Ab cash_used bill ki raqam
se bhi zyada nahi ho sakta, aur har payment type par check chalta hai.
"""
from decimal import Decimal, InvalidOperation

CENT = Decimal('0.01')


def bill_total(lines):
    """lines = [(qty, price), ...] (text ya number) -> Decimal total, 2 decimals."""
    total = Decimal('0')
    for qty, price in lines:
        try:
            total += Decimal(str(qty)) * Decimal(str(price))
        except (InvalidOperation, ValueError):
            raise ValueError('Qty / price theek nahi.')
    return total.quantize(CENT)


def cash_used_error(cash_used, paid, lines):
    """None when fine, else the message to show. cash_used must be >= 0, <= paid and <= bill total."""
    cash_used, paid = Decimal(cash_used or 0), Decimal(paid or 0)
    if cash_used < 0:
        return 'Cash used cannot be negative.'
    if cash_used == 0:
        return None
    try:
        total = bill_total(lines)
    except ValueError as exc:
        return str(exc)
    if cash_used > paid:
        return 'Cash used cannot be more than total paid amount!'
    if cash_used > total:
        return 'Cash used (Rs. %s) cannot be more than the bill total (Rs. %s)!' % (f'{cash_used:,.2f}', f'{total:,.2f}')
    return None
