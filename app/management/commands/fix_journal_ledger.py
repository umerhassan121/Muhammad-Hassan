from django.core.management.base import BaseCommand

from app.ledger.posting import write_ledger_for_entry
from app.models import JournalEntry


class Command(BaseCommand):
    help = 'Write missing General Ledger rows for posted journal entries. Dry run unless --confirm.'

    def add_arguments(self, parser):
        parser.add_argument('--confirm', action='store_true')

    def handle(self, *args, **options):
        entries = JournalEntry.objects.filter(
            status__in=['posted', 'reversed'], ledger_entries__isnull=True).order_by('entry_date', 'id')
        entries = list(entries)
        for entry in entries:
            self.stdout.write(f'{entry.entry_no}  {entry.entry_date}  {entry.total_debit()}')
            if options['confirm']:
                write_ledger_for_entry(entry)
        word = 'Fixed' if options['confirm'] else 'Found (nothing saved)'
        self.stdout.write(f'{word}: {len(entries)}')
