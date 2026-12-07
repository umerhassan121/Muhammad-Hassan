"""Ek baar chalayen: purani cash entries ka source-wise hissa (opening snapshot) save karta hai.

    python manage.py backfill_cash_shares            # pehli baar
    python manage.py backfill_cash_shares --force    # dobara (pehle ke saare saved hissay mita kar naya snapshot)

Step 8 (move_child_cash_to_pockets) ke baad --force sirf root sources ka snapshot likhta hai aur muntaqili ka nishan barqarar rakhta hai.
Is ke baad Cash ka batwara saved CashSourceShare rows se banta hai (har nayi cash entry apna source khud likhti hai).
"""
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Take the opening snapshot of the per-source cash split (run once after deploying the CashSourceShare table).'

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true',
                            help='Take the snapshot again (deletes every saved share first).')
        parser.add_argument('--check', action='store_true',
                            help='Only compare the stored totals (what the dashboard reads) with the real rows.')
        parser.add_argument('--rebuild', action='store_true',
                            help='Only add the stored totals up again from the real rows.')

    def handle(self, *args, **opts):
        from app.utils.income_cash_split import backfill_shares, check_totals, rebuild_totals
        if opts['check']:
            bad = check_totals()
            if not bad:
                self.stdout.write(self.style.SUCCESS('Stored totals real rows se bilkul milte hain.'))
            for sid, origin, stored, real in bad:
                self.stdout.write(self.style.ERROR('source %s %s: stored %s, asal %s' % (sid, origin, stored, real)))
            if bad:
                self.stdout.write('Theek karne ke liye: python manage.py backfill_cash_shares --rebuild')
            return
        if opts['rebuild']:
            self.stdout.write(self.style.SUCCESS('Totals dobara bane: %d.' % rebuild_totals()))
            return
        n = backfill_shares(force=opts['force'])
        if n is None:
            self.stdout.write(self.style.WARNING('Snapshot pehle se maujood hai. Dobara lene ke liye --force lagayen.'))
        else:
            self.stdout.write(self.style.SUCCESS('Snapshot ban gaya: %d hissay save hue.' % n))
