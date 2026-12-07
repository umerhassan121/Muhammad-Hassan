"""Step 8: main cash mein jo hissa child sources ka hai use unke apne pockets mein le jao (kul cash nahi badalta).

    python manage.py move_child_cash_to_pockets --check            # sirf dikhata hai, kuch nahi badalta
    python manage.py move_child_cash_to_pockets --apply            # asli muntaqili (pehle BACKUP lein)
    python manage.py move_child_cash_to_pockets --check --cutoff 2026-11-20      # (zaroorat ho to, neeche dekhein)

--cutoff: Step 2-5 chalane ke baad jo 'Parent ke paise se' kharid / daily entry hui, unki ParentDue rows memo hain
magar naye tareeqe ki (paisa seedha main cash se kata). Command aisi rows ko pehli pocket entry / asli wapsi ke
waqt se pehchanta hai. Agar aap ne Step 2 chalane ke baad sab se pehle yehi cheez ki thi to us tareekh se pehle
wali rows hi purani hain - tab --cutoff YYYY-MM-DD (Step 2 chalane ki tareekh) dein; --check ka output dekh kar tay karein.
Dobara --apply chalane par kuch double nahi hota.
"""
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Child sources ka purana cash hissa Main Cash se nikal kar unke apne pockets mein muntaqil karta hai.'

    def add_arguments(self, parser):
        parser.add_argument('--check', action='store_true', help='Sirf dikhao (kuch nahi badalta).')
        parser.add_argument('--apply', action='store_true', help='Asli muntaqili (ek transaction mein).')
        parser.add_argument('--cutoff', default='',
                            help="YYYY-MM-DD: is waqt ke baad ki memo ParentDue rows naye tareeqe ki maani jayen.")

    def handle(self, *args, **opts):
        from app.utils import child_cash_migration as mig
        from app.utils.income_cash_split import shares_ready

        if bool(opts['check']) == bool(opts['apply']):
            raise CommandError('Ya --check lagayen ya --apply (dono ek saath nahi).')
        if mig.already_applied():
            self.stdout.write(self.style.WARNING('Muntaqili pehle ho chuki hai - kuch karne ki zaroorat nahi.'))
            return

        cutoff, auto = None, False
        if opts['cutoff']:
            try:
                cutoff = datetime.fromisoformat(opts['cutoff'])
            except ValueError:
                raise CommandError('--cutoff ki tareekh durust nahi (misaal: 2026-11-20).')
        else:
            cutoff, auto = mig.auto_cutoff(), True

        if not shares_ready():
            self.stdout.write(self.style.ERROR(
                'Opening snapshot nahi bana. Pehle `python manage.py backfill_cash_shares` chalayen, phir yeh.'))
            if opts['apply']:
                raise CommandError('Snapshot ke baghair apply nahi ho sakta.')

        plan, _own, info, names = mig.build_plan(cutoff)
        for line in mig.describe_check(plan, names):
            self.stdout.write(line)
        self.stdout.write('')
        self.stdout.write('ParentDue rows: purani memo (hisaab mein) %d, naye tareeqe ki memo (chhor di) %d, '
                          'asli transfer (chhor di) %d.' % (info['legacy_due'], info['new_memo_due'], info['real_due']))
        self.stdout.write('Cutoff: %s%s' % (cutoff.strftime('%Y-%m-%d %H:%M') if cutoff else 'koi nahi (sab memo rows purani)',
                                            ' (khud pehchana)' if auto and cutoff else ''))
        if cutoff is None and info['legacy_due']:
            self.stdout.write(self.style.WARNING(
                'Agar Step 2-5 chalane ke baad aap ne "Parent ke paise se" kharid ya entry ki hai to us tareekh '
                'se --cutoff dein, warna us ka paisa child ke hissay mein ginay ka khatra hai.'))

        if opts['check']:
            self.stdout.write(self.style.SUCCESS('Sirf check tha - kuch nahi badla. Theek ho to --apply chalayen (pehle backup).'))
            return

        try:
            done = mig.apply_plan(cutoff)
        except ValueError as exc:
            raise CommandError(str(exc))
        self.stdout.write(self.style.SUCCESS(
            'Muntaqili mukammal: Rs. %s child pockets mein gaye (%d child). Main Cash ab Rs. %s.'
            % ('{:,.2f}'.format(done['total_moved']), len(done['moves']), '{:,.2f}'.format(done['main_after']))))
