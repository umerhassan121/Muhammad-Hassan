from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from app.models import Account, AccountType, JournalEntry, JournalEntryItem, LedgerEntry


class JournalLedgerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('boss', 'b@x.com', 'pass12345!')
        kind, _ = AccountType.objects.get_or_create(name='T Asset', defaults={'account_class': 'asset', 'code': 'TA'}
                                                    if 'code' in [f.name for f in AccountType._meta.fields]
                                                    else {'account_class': 'asset'})
        self.a = Account.objects.create(code='T1', name='A', account_type=kind)
        self.b = Account.objects.create(code='T2', name='B', account_type=kind)

    def make(self, status='draft'):
        entry = JournalEntry.objects.create(entry_date=str(date.today()), description='x', status=status)
        for acc, debit in ((self.a, True), (self.b, False)):
            JournalEntryItem.objects.create(journal_entry=entry, account=acc, is_debit=debit, amount=Decimal('5'))
        return entry

    def net(self, acc):
        return sum(r.debit - r.credit for r in LedgerEntry.objects.filter(account=acc))

    def test_post_writes_two_rows(self):
        entry = self.make()
        entry.post(self.user)
        self.assertEqual(LedgerEntry.objects.filter(journal_entry=entry).count(), 2)
        self.assertEqual((self.net(self.a), self.net(self.b)), (5, -5))

    def test_reverse_cancels_even_old_entry(self):
        entry = self.make(status='posted')
        entry.refresh_from_db()
        entry.reverse(self.user)
        self.assertEqual(LedgerEntry.objects.count(), 4)
        self.assertEqual((self.net(self.a), self.net(self.b)), (0, 0))

    def test_command_repairs_once(self):
        self.make(status='posted')
        call_command('fix_journal_ledger')
        self.assertEqual(LedgerEntry.objects.count(), 0)
        call_command('fix_journal_ledger', confirm=True)
        call_command('fix_journal_ledger', confirm=True)
        self.assertEqual(LedgerEntry.objects.count(), 2)
