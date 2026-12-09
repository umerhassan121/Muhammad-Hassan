"""Wholesale Step 3: credit limit check.

check_credit(customer, new_amount) -> (ok, message)
  - credit_limit 0 (ya customer None) ho to hamesha ok.
  - used + new_amount limit se zyada ho to ok=False aur saaf message.
`evaluate_credit` pure hai (Django nahi chahiye), is liye uska test alag chalta hai.
"""
from decimal import Decimal

ZERO = Decimal('0.00')


def _d(v):
    return v if isinstance(v, Decimal) else Decimal(str(v or 0))


def _fmt(v):
    return f'Rs {_d(v):,.2f}'


def evaluate_credit(limit, used, new_amount):
    """Pure: (ok, message). limit <= 0 ka matlab koi hadd nahi."""
    limit, used, new_amount = _d(limit), _d(used), _d(new_amount)
    if limit <= 0:
        return True, ''
    if used + new_amount <= limit:
        return True, ''
    over = used + new_amount - limit
    return False, (
        f'Credit limit exceeded: limit {_fmt(limit)}, used so far {_fmt(used)}, '
        f'this order amount {_fmt(new_amount)}. {_fmt(over)} over the limit.'
    )


def check_credit(customer, new_amount):
    if customer is None:
        return True, ''
    limit = getattr(customer, 'credit_limit', None) or ZERO
    if _d(limit) <= 0:
        return True, ''
    return evaluate_credit(limit, customer.credit_used(), new_amount)
