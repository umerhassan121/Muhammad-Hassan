"""posting_income.py - Income Sources -> general ledger.

Only what a source books by hand moves the main Cash Balance, so only that is booked here:

    Daily entry (manual source)   Dr Cash      Cr Source Income        (income typed in)
                                  Dr Expense   Cr Cash                 (expense typed in)
    Saving jama                   Dr Source Savings   Cr Cash          (money put aside)
    Saving nikalo                 Dr Cash             Cr Source Savings

Sales / purchase figures of the automatic sources are NOT booked again: Sale and Purchase already book them.
The cash-book row that goes with each of these moves (description starts with "Income Source ") is skipped by
classify_cash_row, so nothing lands in 'Unclassified Cash Movements' and nothing is counted twice.
Old entries (cash_tracked = False) are never booked.
"""
from ..models import Account, AccountType, IncomeEntry, PostingRule, SavingEntry, ServiceIncome, ServicePayment
from .posting import DEFAULT_CHART, SOURCES, _day, account_for, cust, optional_account, post_entry, reverse_posting
from .posting_core import C, D, q2

__all__ = ['post_income_entry', 'post_income_saving', 'post_service_income', 'post_service_payment']


def _mapped(key):
    """The account behind a posting key; the two Income Source accounts are created on first use."""
    acc = optional_account(key)
    if acc:
        return acc
    row = next((r for r in DEFAULT_CHART if r[0] == key), None)
    if row is None:
        return account_for(key)                      # raises PostingError with the usual hint
    _key, code, name, cls, flags, type_name = row
    atype = AccountType.objects.filter(account_class=cls, is_active=True).order_by('id').first()
    if not atype:
        atype = AccountType.objects.create(name=type_name, code=cls[:3].upper() + 'T', account_class=cls)
    account, _ = Account.objects.get_or_create(code=code, defaults={'name': name, 'account_type': atype, **flags})
    PostingRule.objects.get_or_create(key=key, defaults={'account': account})
    return account


def post_income_entry(entry, user=None, repost=False):
    """A manual daily entry of a source (income and / or expense) that went through the main cash."""
    if not entry.cash_tracked:
        return None
    income, expense = q2(entry.income), q2(entry.expense)
    if income <= 0 and expense <= 0:
        reverse_posting('income_entry', entry.pk, user=user, reason='Entry is now empty')
        return None
    cash, name = account_for('cash'), entry.source.name
    lines = []
    if income > 0:
        lines += [D(cash, income, f'{name} income'), C(_mapped('source_income'), income, f'{name} income')]
    if expense > 0:
        lines += [D(optional_account('source_expense') or account_for('expense_default'), expense, f'{name} expense'),
                  C(cash, expense, f'{name} expense')]
    return post_entry(
        entry_date=_day(entry.entry_date), entry_type='receipt' if income >= expense else 'payment',
        source_type='income_entry', source_id=entry.pk,
        description=f'Income Source {name} - daily entry {entry.entry_date:%d %b %Y}',
        reference=entry.source.code, lines=lines, user=user, repost=repost,
    )


def post_income_saving(sv, user=None, repost=False):
    """Saving jama (cash -> savings) or nikalo (savings -> cash) of a source."""
    if not sv.cash_tracked:
        return None
    amount = q2(sv.amount)
    if amount <= 0:
        return None
    cash, savings, name = account_for('cash'), _mapped('source_savings'), sv.source.name
    if sv.kind == 'in':
        lines = [D(savings, amount, f'{name} saving'), C(cash, amount, f'{name} saving put aside')]
    else:
        lines = [D(cash, amount, f'{name} saving taken out'), C(savings, amount, f'{name} saving')]
    return post_entry(
        entry_date=_day(sv.entry_date), entry_type='payment' if sv.kind == 'in' else 'receipt',
        source_type='income_saving', source_id=sv.pk,
        description=f'Income Source {name} - saving {"jama" if sv.kind == "in" else "nikala"}',
        reference=sv.source.code, lines=lines, user=user, repost=repost,
    )


def post_service_income(svc, user=None, repost=False):
    """A service given to a customer: the whole amount is income and a receivable (the customer's baqi);
    what the customer pays is booked by post_service_payment. The cost (parts / labour) is paid from the cash."""
    amount, cost = q2(svc.amount), q2(svc.cost)
    if amount <= 0:
        return None
    name, party = svc.source.name, (cust(svc.customer_id) if svc.customer_id else '')
    lines = [D(account_for('receivable'), amount, f'Service {svc.service_name}', party),
             C(_mapped('source_income'), amount, f'{name} service income')]
    if cost > 0:
        lines += [D(optional_account('source_expense') or account_for('expense_default'), cost, f'{name} service cost'),
                  C(account_for('cash'), cost, f'{name} service cost paid')]
    return post_entry(
        entry_date=_day(svc.entry_date), entry_type='manual', source_type='service_income', source_id=svc.pk,
        description=f'Income Source {name} - service {svc.service_name}',
        reference=svc.source.code, lines=lines, user=user, repost=repost,
    )


def post_service_payment(pay, user=None, repost=False):
    """Money received for a service (clears the customer's baqi)."""
    amount = q2(pay.amount)
    if amount <= 0:
        return None
    svc = pay.service
    return post_entry(
        entry_date=_day(pay.pay_date), entry_type='receipt', source_type='service_payment', source_id=pay.pk,
        description=f'Income Source {svc.source.name} - service {svc.service_name} (received)',
        reference=svc.source.code,
        lines=[D(account_for('cash'), amount, 'Service payment received'),
               C(account_for('receivable'), amount, 'Customer payment',
                 cust(svc.customer_id) if svc.customer_id else '')],
        user=user, repost=repost,
    )


SOURCES.update({
    'income_entry': (IncomeEntry, post_income_entry),
    'income_saving': (SavingEntry, post_income_saving),
    'service_income': (ServiceIncome, post_service_income),
    'service_payment': (ServicePayment, post_service_payment),
})
