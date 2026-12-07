"""Auto wapsi: jaise hi customer se udhaar ka paisa mil jaye, child apne parent ko uski lagat khud wapas kar de.

Parent ka paisa child ne purchase mein lagaya (ParentDue 'use', purchase item se juri). Jab us maal ki sale ka
paisa customer se mil jata hai, 'wapas kar sakta hai' (recovery_for_source().repayable) barhta hai. Yahan us
raqam ki ParentDue 'repay' row khud likh di jati hai. Pehle se likhi hui wapsi dobara nahi gini jati
(repayable = wasool hua lagat - ab tak ki wapsi), is liye bar bar chalane se kuch double nahi hota.

Yeh ASLI transfer hai (Step 6): wapsi child ke pocket se parent ke cash mein jati hai, aur sirf utni jitna child ke
pocket mein hai (D2); baqi dena ParentDue mein baqi rehta hai. Income, expense aur profit nahi badalte.
Band karne ke liye settings mein INCOME_AUTO_REPAY = False.
"""
import logging
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

log = logging.getLogger(__name__)
ZERO = Decimal('0')
AUTO_NOTE = 'Auto wapsi - customer se paisa mila'


def enabled():
    return bool(getattr(settings, 'INCOME_AUTO_REPAY', True))


def sources_for_sale(sale_id):
    """Child source ids whose parent-money purchase items were (partly) sold in this sale."""
    from app.models import ParentDue, SaleItemBatchUsage
    item_ids = (SaleItemBatchUsage.objects.filter(sale_item__sale_id=sale_id, batch__purchase_item_id__isnull=False)
                .values_list('batch__purchase_item_id', flat=True).distinct())
    return set(ParentDue.objects.filter(kind='use', purchase_item_id__in=list(item_ids))
               .values_list('source_id', flat=True))


def sync_source(source_id, user=None):
    """Write the 'repay' row for what this child can now pay back. Returns the amount repaid (0 if none)."""
    from app.models import IncomeSource, ParentDue
    from app.utils.parent_due_recovery import recovery_for_source
    from django.db.models import Sum

    with transaction.atomic():
        source = IncomeSource.objects.select_for_update().filter(pk=source_id, parent__isnull=False).first()
        if source is None:
            return ZERO
        bal = ZERO
        for kind, tot in ParentDue.objects.filter(source=source).order_by().values_list('kind').annotate(t=Sum('amount')):
            bal += tot if kind == 'use' else -tot
        if bal <= 0:
            return ZERO
        from app.utils import source_cash
        repayable = recovery_for_source(source, bal)['repayable']
        amount = source_cash.repay_amount(repayable, source_cash.pocket_balance(source.id), bal)
        if amount <= 0:
            return ZERO
        try:
            with transaction.atomic():
                ParentDue.objects.create(source=source, kind='repay', amount=amount, note=AUTO_NOTE,
                                         created_by=user, cash_moved=True)
                source_cash.child_pays_parent(source, amount, user, '%s - %s' % (AUTO_NOTE, source.name))
        except ValidationError:                      # pocket ek dam kam ho gaya: agli baar dobara koshish
            return ZERO
        return amount


def sync_for_sale(sale_id):
    """Entry point for the signals. Never raises: a sale / customer payment must not fail because of this."""
    if not enabled():
        return
    try:
        for sid in sources_for_sale(sale_id):
            sync_source(sid)
    except Exception:                                    # pragma: no cover - safety net
        log.exception('income auto repay failed for sale %s', sale_id)
