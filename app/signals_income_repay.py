"""Customer paisa de to child ki parent ko wapsi khud likhi jaye (see app/utils/income_auto_repay.py).

Customer payments (ledger pay, sale payment) sab sale.save() se Sale.paid badalte hain, aur cash sale ka batch
usage bill ke baad banta hai, is liye Sale aur SaleItemBatchUsage dono par sunte hain. Kaam transaction ke
commit ke baad hota hai.
"""
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from app.models import Sale, SaleItemBatchUsage


def _later(sale_id):
    from app.utils.income_auto_repay import enabled, sync_for_sale
    if sale_id and enabled():
        transaction.on_commit(lambda: sync_for_sale(sale_id))


@receiver(post_save, sender=Sale, dispatch_uid='income_auto_repay_sale')
def _sale_saved(sender, instance, **kwargs):
    _later(instance.pk)


@receiver(post_save, sender=SaleItemBatchUsage, dispatch_uid='income_auto_repay_usage')
def _usage_saved(sender, instance, created, **kwargs):
    if created:
        _later(getattr(instance.sale_item, 'sale_id', None))
