"""Commission ka khaalis hisaab (Django ke baghair test hota hai)."""
from decimal import Decimal, ROUND_HALF_UP


def pick_rule(rules, user_id, day):
    """rules = [(salesman_id ya None, from_date, id, percent, applies_on)]. Salesman wala pehle, phir naya."""
    ok = [r for r in rules if r[0] in (None, user_id) and r[1] <= day]
    return max(ok, key=lambda r: (r[0] is not None, r[1], r[2])) if ok else None


def summarize(entries):
    """entries = [(day, raqam (return manfi), percent)] -> (kul, [(mahina, commission)])."""
    months = {}
    for day, amount, percent in entries:
        key = day.strftime('%Y-%m')
        months[key] = months.get(key, Decimal('0')) + Decimal(amount) * Decimal(percent) / 100
    money = lambda v: v.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return money(sum(months.values(), Decimal('0'))), [(k, money(v)) for k, v in sorted(months.items())]
