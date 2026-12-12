"""Delivered magar be-invoice orders ka invoice banao (stock kam + accounts):
    python manage.py backfill_delivered_invoices --dry-run
    python manage.py backfill_delivered_invoices

Pehle 'bill_no' ki 17 akshar ki hadd se auto-invoice fail hota tha. Fix (migration 0151) ke baad ye command
un orders ka invoice bana deta hai. Invoice ki tareekh aaj ki lagti hai (locked mahine mein fail hoga).
"""
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from app.customer import store_orders
from app.models import SaleOrder


class Command(BaseCommand):
    help = 'Delivered par atke (invoice na bane) orders ka invoice banao.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Sirf list dikhao, kuch banao nahi.')

    def handle(self, *args, **opts):
        qs = (SaleOrder.objects.filter(status='delivered', converted_to_sale__isnull=True)
              .order_by('id'))
        fallback = User.objects.filter(is_superuser=True, is_active=True).first()
        done = failed = 0
        for o in qs:
            if opts['dry_run']:
                self.stdout.write(f'{o.order_no}: invoice banna baqi')
                continue
            sale = store_orders.auto_invoice_delivered(o, o.created_by or fallback)
            if sale:
                done += 1
                self.stdout.write(self.style.SUCCESS(f'{o.order_no}: invoice {sale.bill_no} ban gaya'))
            else:
                failed += 1
                self.stdout.write(self.style.ERROR(f'{o.order_no}: nahi bana (log dekhein)'))
        if not opts['dry_run']:
            self.stdout.write(f'Ho gaya: {done}, fail: {failed}')
