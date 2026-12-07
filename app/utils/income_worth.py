"""Income Sources: Kul Sampatti (total worth) - the ONE place where the formula lives.

    Kul Sampatti = Cash + Stock (at cost) + Lena - Dena

Information only (an estimate, not a balance sheet): it is never added to income, expense or profit.
No Django imports on purpose, so the arithmetic can be tested without Django.
"""
from decimal import Decimal

ZERO = Decimal('0')

FORMULA = 'Kul Sampatti = Cash + Stock + Lena \u2212 Dena'
# (label, meaning) - shown on the page next to the tile, so the text always matches the code above
PARTS = (
    ('Cash', 'Is source ke paas maujood cash (child ho to uski pocket; root ho to main cash + children ki pockets).'),
    ('Stock', 'Bacha hua maal apni kharid (lagat) ki qeemat par - bechne ki qeemat par nahi.'),
    ('Lena', 'Jo paisa aana hai: customers ka baqi + dusron ko diye qarz + children ka payable.'),
    ('Dena', 'Jo paisa dena hai: vendors ka baqi + dusron se liye qarz + parent ka due.'),
)


def worth(cash, stock, lena, dena):
    """{'cash','stock','lena','dena','net'} - None counts as 0."""
    cash, stock, lena, dena = (v or ZERO for v in (cash, stock, lena, dena))
    return {'cash': cash, 'stock': stock, 'lena': lena, 'dena': dena, 'net': cash + stock + lena - dena}


def cash_difference(counted, cash):
    """Counted cash minus the Cash part (positive = more cash than the books say). None for no input."""
    if counted is None:
        return None
    return Decimal(str(counted)) - (cash or ZERO)
