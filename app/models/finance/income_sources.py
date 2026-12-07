"""Models: finance/income_sources.

Parent -> child income sources with a daily income / expense (profit) entry per source.
Example: "Poultry Farm" (parent) -> "Eggs", "Meat" (children). Every source, parent or child,
can carry its own daily entry; a parent's total also includes all of its children.
"""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


LINK_MANUAL = 'manual'
LINK_SALES = 'sales'
LINK_CATEGORY = 'category'
LINK_CHOICES = [
    (LINK_MANUAL, 'Manual daily entry'),
    (LINK_SALES, 'Automatic from Sales / POS (by warehouse)'),
    (LINK_CATEGORY, 'Automatic by Product Category'),
]


EXP_COGS = 'cogs'
EXP_PURCHASE = 'purchase'
EXPENSE_BASIS_CHOICES = [
    (EXP_COGS, 'Cost of goods sold (only what was sold)'),
    (EXP_PURCHASE, 'Purchases (everything bought that day)'),
]


class IncomeSource(models.Model):
    """A source of income. `parent` empty = main (parent) source, otherwise a child source."""

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20, unique=True, editable=False)
    parent = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True,
                               related_name='children')
    description = models.TextField(blank=True, default='')
    is_active = models.BooleanField(default=True)
    # Manual: income / expense typed in every day.  Sales: taken automatically from Sales / POS
    # (income = net sales, expense = cost of the goods sold, same as Profit Analysis).
    link_type = models.CharField(max_length=10, choices=LINK_CHOICES, default=LINK_MANUAL)
    # Sales link only: count just this warehouse / store. Empty = all sales.
    link_warehouse = models.ForeignKey('Warehouse', on_delete=models.PROTECT, null=True, blank=True,
                                       related_name='income_sources')
    # Sales link only: where the expense comes from. COGS (default, same as Profit Analysis) or the
    # purchases of the day. Only ONE basis per source, so nothing is counted twice.
    expense_basis = models.CharField(max_length=10, choices=EXPENSE_BASIS_CHOICES, default=EXP_COGS)
    # Optional saving goal of this source: how much to put aside (and by when). Progress = saving balance / target.
    saving_target = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    saving_target_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='income_sources_created')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Income Source'
        verbose_name_plural = 'Income Sources'

    def __str__(self):
        return f"{self.code} - {self.name}"

    def save(self, *args, **kwargs):
        if not self.code:
            n = 0
            last = IncomeSource.objects.order_by('-id').first()
            if last and last.code:
                try:
                    n = int(last.code.split('-')[1])
                except Exception:
                    n = 0
            n += 1
            while IncomeSource.objects.filter(code='IS-%04d' % n).exists():
                n += 1
            self.code = 'IS-%04d' % n
        super().save(*args, **kwargs)

    @property
    def is_sales_linked(self):
        """True for every automatic source (by warehouse or by product category)."""
        return self.link_type in (LINK_SALES, LINK_CATEGORY)

    @property
    def is_category_linked(self):
        return self.link_type == LINK_CATEGORY

    @property
    def uses_purchases(self):
        return self.is_sales_linked and self.expense_basis == EXP_PURCHASE

    @property
    def is_parent(self):
        return self.parent_id is None

    def get_full_path(self):
        names, cur, hops = [self.name], self.parent, 0
        while cur is not None and hops < 50:
            names.append(cur.name)
            cur = cur.parent
            hops += 1
        return ' > '.join(reversed(names))


class IncomeSourceCategory(models.Model):
    """A product category that belongs to a category-linked source. One category -> at most one source,
    so every sale / purchase line lands in exactly one source (nothing is counted twice)."""

    source = models.ForeignKey(IncomeSource, on_delete=models.CASCADE, related_name='category_links')
    category = models.OneToOneField('Category', on_delete=models.CASCADE, related_name='income_source_link')

    class Meta:
        verbose_name = 'Income Source Category'
        verbose_name_plural = 'Income Source Categories'

    def __str__(self):
        return f"{self.source.name} <- {self.category.name}"


class IncomeEntry(models.Model):
    """Income and expense booked on one source on one day (a source can have many entries per day). Profit = income - expense."""

    source = models.ForeignKey(IncomeSource, on_delete=models.PROTECT, related_name='entries')
    entry_date = models.DateField(default=date.today)
    income = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0'))
    expense = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0'))
    note = models.CharField(max_length=255, blank=True, default='')
    # Manual entries move the main Cash Balance: cash_net = (income - expense) already posted to cash.
    # cash_tracked False = an old entry from before this feature - its edits / deletes never touch cash.
    cash_tracked = models.BooleanField(default=False)
    cash_net = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0'))
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='income_entries_created')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-entry_date', 'source__name']
        verbose_name = 'Income Entry'
        verbose_name_plural = 'Income Entries'
        indexes = [
            models.Index(fields=['entry_date'], name='app_incentry_date_idx'),
        ]

    def __str__(self):
        return f"{self.source.name} {self.entry_date}: {self.profit}"

    @property
    def profit(self):
        return (self.income or Decimal('0')) - (self.expense or Decimal('0'))


SAVING_IN = 'in'
SAVING_OUT = 'out'
SAVING_KIND_CHOICES = [
    (SAVING_IN, 'Saving jama (deposit)'),
    (SAVING_OUT, 'Saving nikala (withdraw)'),
]


class SavingEntry(models.Model):
    """A manual saving entry of one source: money put aside (in) or taken back out (out).
    Balance = sum(in) - sum(out). It is kept apart from income / expense, so profit is never changed."""

    source = models.ForeignKey(IncomeSource, on_delete=models.PROTECT, related_name='savings')
    entry_date = models.DateField(default=date.today)
    kind = models.CharField(max_length=3, choices=SAVING_KIND_CHOICES, default=SAVING_IN)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    note = models.CharField(max_length=255, blank=True, default='')
    # True = this entry moved the main Cash Balance (jama takes cash out, nikalo puts it back)
    cash_tracked = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='income_savings_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-entry_date', '-id']
        verbose_name = 'Source Saving'
        verbose_name_plural = 'Source Savings'
        indexes = [
            models.Index(fields=['source', 'entry_date'], name='app_incsaving_src_date_idx'),
        ]

    def __str__(self):
        return f"{self.source.name} {self.entry_date}: {'+' if self.kind == SAVING_IN else '-'}{self.amount}"

    @property
    def signed(self):
        return self.amount if self.kind == SAVING_IN else -self.amount


class ServiceIncome(models.Model):
    """A service given by a (manual) source: Repair, Delivery, ... Income = amount on entry_date; cost (parts /
    labour paid in cash) is the expense. The part not yet received is the customer's baqi (udhaar)."""

    source = models.ForeignKey(IncomeSource, on_delete=models.PROTECT, related_name='services')
    entry_date = models.DateField(default=date.today)
    service_name = models.CharField(max_length=120)
    customer = models.ForeignKey('app.Customer', on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='income_services')
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    cost = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0'))
    note = models.CharField(max_length=255, blank=True, default='')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='income_services_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-entry_date', '-id']
        verbose_name = 'Service Income'
        verbose_name_plural = 'Service Incomes'
        indexes = [models.Index(fields=['source', 'entry_date'], name='app_incservice_src_date_idx')]

    def __str__(self):
        return f"{self.source.name}: {self.service_name} {self.amount}"


class ServicePayment(models.Model):
    """Money received for a service - at the time of the service or later. Goes into the main Cash Balance."""

    service = models.ForeignKey(ServiceIncome, on_delete=models.CASCADE, related_name='payments')
    pay_date = models.DateField(default=date.today)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    note = models.CharField(max_length=255, blank=True, default='')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='income_service_payments_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['pay_date', 'id']
        verbose_name = 'Service Payment'
        verbose_name_plural = 'Service Payments'

    def __str__(self):
        return f"{self.service_id}: {self.amount} on {self.pay_date}"


DUE_USE = 'use'
DUE_REPAY = 'repay'
PARENT_DUE_KIND_CHOICES = [
    (DUE_USE, "Parent ka paisa use kiya"),
    (DUE_REPAY, "Parent ko wapas diya"),
]


class ParentDue(models.Model):
    """What a child source owes its parent. 'use' = the child bought something with the parent's money
    (the child must pay it back); 'repay' = the child paid it back. Balance = sum(use) - sum(repay).
    Rows with cash_moved=True are REAL cash transfers child pocket <-> parent's cash; income, expense and profit never change."""

    source = models.ForeignKey(IncomeSource, on_delete=models.PROTECT, related_name='parent_dues')
    entry_date = models.DateField(default=date.today)
    kind = models.CharField(max_length=6, choices=PARENT_DUE_KIND_CHOICES, default=DUE_USE)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    note = models.CharField(max_length=255, blank=True, default='')
    # Set when the daily entry itself was marked "kharcha parent ke paise se" - deleting that entry removes this row.
    entry = models.ForeignKey(IncomeEntry, on_delete=models.SET_NULL, null=True, blank=True, related_name='due_rows')
    # Set when a purchase item was ticked "Parent ke paise se" - the row goes away with that purchase item.
    purchase_item = models.ForeignKey('PurchaseItem', on_delete=models.CASCADE, null=True, blank=True,
                                      related_name='parent_due_rows')
    # True: is row ke saath asli paisa child pocket <-> parent ke cash mein gaya (Step 6). Purani / purchase-item /
    # entry se juri rows memo hain (False) - delete par cash ulta nahi hota.
    cash_moved = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='income_parent_dues_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-entry_date', '-id']
        verbose_name = 'Parent Due'
        verbose_name_plural = 'Parent Dues'
        indexes = [models.Index(fields=['source', 'entry_date'], name='app_incdue_src_date_idx')]

    def __str__(self):
        return f"{self.source.name} {self.entry_date}: {'+' if self.kind == DUE_USE else '-'}{self.amount}"

    @property
    def signed(self):
        return self.amount if self.kind == DUE_USE else -self.amount


class CashSourceShare(models.Model):
    """Real record of how every main-cash movement is split between income sources.

    One row = one source's share of one CashTransaction (amount is signed: + raises that source's cash,
    - lowers it). A cash move that belongs to no source (opening, expenses, loans ...) has no row and stays
    in "Common". Rows with txn = NULL are the opening snapshot written once by `backfill_cash_shares`
    (they carry the same origin tags); the single origin='marker' row says the snapshot was taken."""

    txn = models.ForeignKey('CashTransaction', on_delete=models.CASCADE, null=True, blank=True,
                            related_name='source_shares')
    source = models.ForeignKey(IncomeSource, on_delete=models.CASCADE, null=True, blank=True,
                               related_name='cash_shares')
    origin = models.CharField(max_length=20, db_index=True)
    amount = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0'))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Cash Source Share'
        verbose_name_plural = 'Cash Source Shares'
        indexes = [models.Index(fields=['source', 'origin'], name='app_cashshare_src_org_idx')]

    def __str__(self):
        return f"{self.origin} {self.source_id}: {self.amount}"


class CashSourceTotal(models.Model):
    """Stored running total of CashSourceShare per (source, origin), so the Income Sources dashboard reads a
    handful of rows instead of adding up the whole history on every page load. Kept in step by
    app.utils.cash_source.write_shares (+ the delete signal below); `backfill_cash_shares --check` compares
    it with the real rows and `--rebuild` repairs it."""

    source = models.ForeignKey(IncomeSource, on_delete=models.CASCADE, related_name='cash_totals')
    origin = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0'))

    class Meta:
        verbose_name = 'Cash Source Total'
        verbose_name_plural = 'Cash Source Totals'
        constraints = [models.UniqueConstraint(fields=['source', 'origin'], name='app_cashtotal_src_org_uniq')]

    def __str__(self):
        return f"{self.origin} {self.source_id}: {self.amount}"


class SourceCash(models.Model):
    """A child source's OWN cash (pocket), kept apart from the Main Cash (which holds only the parent's money).

    One row per child source. The running `balance` is changed only through app.utils.source_cash.post(),
    which also writes the ledger row (SourceCashTransaction). Root sources and Common have no pocket: their
    money stays in the Main Cash (CashBalance)."""

    source = models.OneToOneField(IncomeSource, on_delete=models.CASCADE, related_name='pocket')
    balance = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0'))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Source Cash (child pocket)'
        verbose_name_plural = 'Source Cash (child pockets)'

    def __str__(self):
        return f"{self.source_id}: {self.balance}"


class SourceCashTransaction(models.Model):
    """Ledger of one child pocket: every rupee in or out, with the balance after it."""

    DIRECTIONS = [('in', 'Cash aaya'), ('out', 'Cash gaya')]

    source = models.ForeignKey(IncomeSource, on_delete=models.CASCADE, related_name='pocket_txns')
    date = models.DateTimeField(default=timezone.now)
    direction = models.CharField(max_length=3, choices=DIRECTIONS)
    amount = models.DecimalField(max_digits=15, decimal_places=2)            # always > 0; direction gives the sign
    balance_after = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0'))
    origin = models.CharField(max_length=20, db_index=True)                  # see app.utils.source_cash.LABELS
    description = models.CharField(max_length=255, blank=True, default='')
    sale = models.ForeignKey('Sale', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    purchase = models.ForeignKey('Purchase', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    cash_txn = models.ForeignKey('CashTransaction', null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name='+')                           # the Main Cash side of a transfer
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        verbose_name = 'Source Cash Transaction'
        verbose_name_plural = 'Source Cash Transactions'
        ordering = ['-date', '-id']
        indexes = [models.Index(fields=['source', 'date'], name='app_srccash_src_date_idx')]

    def __str__(self):
        return f"{self.source_id} {self.direction} {self.amount} ({self.origin})"


SDUE_LEND = 'lend'
SDUE_REPAY = 'repay'
SOURCE_DUE_KIND_CHOICES = [
    (SDUE_LEND, "Udhaar liya"),
    (SDUE_REPAY, "Wapas diya"),
]


class SourceDue(models.Model):
    """Udhaar ek source se doosre source ko (System 5). 'lend' = borrower ne lender se paisa liya (asli cash transfer:
    lender ka cash kam, borrower ka zyada); 'repay' = borrower ne wapas kiya. Baqi dena = sum(lend) - sum(repay)
    har (lender, borrower) jore ka. Income, expense ya profit nahi badalta. Parent <-> child ka jora ParentDue se
    chalta hai, yahan nahi. Asli paisa source_cash.transfer_cash() hilata hai (D8-D13: PDF Child_Own_Cash_Plan)."""

    lender = models.ForeignKey(IncomeSource, on_delete=models.PROTECT, related_name='dues_lent')
    borrower = models.ForeignKey(IncomeSource, on_delete=models.PROTECT, related_name='dues_borrowed')
    kind = models.CharField(max_length=6, choices=SOURCE_DUE_KIND_CHOICES, default=SDUE_LEND)
    amount = models.DecimalField(max_digits=15, decimal_places=2)            # hamesha > 0
    entry_date = models.DateField(default=date.today)
    note = models.CharField(max_length=255, blank=True, default='')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='source_dues_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-entry_date', '-id']
        verbose_name = 'Source Due (udhaar)'
        verbose_name_plural = 'Source Dues (udhaar)'
        indexes = [models.Index(fields=['lender', 'borrower'], name='app_srcdue_pair_idx')]

    def __str__(self):
        return f"{self.borrower_id} <- {self.lender_id}: {'+' if self.kind == SDUE_LEND else '-'}{self.amount}"

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.lender_id and self.lender_id == self.borrower_id:
            raise ValidationError('Lene wala aur dene wala ek hi source nahi ho sakta.')
        if self.amount is not None and self.amount <= 0:
            raise ValidationError('Raqam zero se zyada honi chahiye.')


class ProfitTarget(models.Model):
    """Monthly profit target for the Profit Forecast page. source = None means the whole business
    ("Kul"); otherwise the target of that one source. One row per source (and one for Kul)."""

    source = models.ForeignKey(IncomeSource, null=True, blank=True, on_delete=models.CASCADE, related_name='profit_targets')
    monthly_target = models.DecimalField(max_digits=15, decimal_places=2)
    previous_target = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)   # before the last change
    updated_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Profit Target'
        verbose_name_plural = 'Profit Targets'
        constraints = [models.UniqueConstraint(fields=['source'], name='app_profittarget_src_uniq')]

    def __str__(self):
        return f"{self.source_id or 'Kul'}: {self.monthly_target}"


from django.db.models.signals import post_delete  # noqa: E402
from django.dispatch import receiver  # noqa: E402


@receiver(post_delete, sender=CashSourceShare)
def _cash_share_deleted(sender, instance, **kwargs):
    """A share row went away (e.g. its cash transaction was deleted): take it out of the stored total."""
    if instance.source_id and instance.origin != 'marker' and instance.amount:
        from django.db.models import F
        CashSourceTotal.objects.filter(source_id=instance.source_id, origin=instance.origin).update(
            amount=F('amount') - instance.amount)

