"""Sale ka cash ab EK hi jagah se post hota hai.

Child source ki bikri ka cash us child ke apne pocket mein jata hai, refund pocket se (Step 2/3 routing).
Pehle: Sale.save poori sale ki raqam gina (udhaar samet), POS sirf cash wali payment, customer payment sirf
mili hui raqam, aur order se bani invoice ki advance raqam kahin post hi nahi hoti thi. Ab har jagah
post_sale_cash() chalta hai: sirf WAHI raqam jo asal me cash mein aayi (ya wapas gayi), us sale se link ho kar
(CashTransaction.sale), aur source ke hissay ke saath (CashSourceShare).

Udhaar kabhi cash me nahi aata: jab customer baad me payment de tab payment wali jagah se post hota hai.
"""
from decimal import Decimal


def post_sale_cash(sale, amount, user, description, refund=False):
    """Money received for `sale` into the main cash (refund=True: money handed back). Raises ValidationError
    when a refund is bigger than the cash balance (same as CashBalance.update_balance). Returns the amount posted."""
    from app.models import CashBalance
    from app.utils.cash_source import sale_shares

    amount = Decimal(amount or 0)
    if amount <= 0:
        return Decimal('0')
    from django.core.exceptions import ValidationError
    try:
        # Child source ki bikri ka paisa child ke pocket mein jata hai (CashBalance.update_balance ki routing),
        # refund pocket se wapas jata hai. related_obj refund par bhi do: pocket ledger row sale se jure.
        CashBalance.update_balance(
            amount=amount,
            transaction_type='withdraw' if refund else 'sale',
            user=user,
            description=description,
            related_obj=sale,
            shares=sale_shares(sale, amount),
            origin='sale_refund' if refund else 'sales',
        )
    except ValidationError as exc:
        if refund:      # kam paise: saaf wajah batao (kuch save nahi hota, caller rollback karta hai)
            raise ValidationError('Refund nahi ho saka: ' + ' '.join(exc.messages))
        raise
    if not refund:
        # Paisa pocket mein aa chuka: auto wapsi ab karo (signal sale.save par pehle chal sakta hai, jab pocket khali tha)
        from django.db import transaction
        from app.utils.income_auto_repay import enabled, sync_for_sale
        if enabled():
            transaction.on_commit(lambda: sync_for_sale(sale.pk))
    return amount
