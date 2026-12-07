"""Testing ke liye: sirf TRANSACTIONS hata do, master data (products, customers, vendors, users, sources,
shareholders, accounts, settings ...) wahin rehta hai.

Chalane ka tareeqa (project folder mein):

    python manage.py clear_transactions                # DRY-RUN: sirf dikhata hai kitni rows hatengi, kuch nahi hatata
    python manage.py clear_transactions --yes          # asli: "DELETE" likhwa kar hata deta hai
    python manage.py clear_transactions --yes --noinput          # bina poochay (script se)
    python manage.py clear_transactions --yes --keep-stock       # stock ki ginti na chhairo
    python manage.py clear_transactions --yes --cash-balance 100000   # Main Cash 100,000 par set karo (default 0)
    python manage.py clear_transactions --yes --only sales,purchases # sirf in groups ko hatao

Groups: sales, purchases, orders, cash, inventory, income, shareholders, services

Hifazat:
  * Default dry-run hai - --yes ke baghair kuch nahi hota.
  * DEBUG=False (live server) par chalne se inkaar karta hai, jab tak --force-live na diya jaye.
  * Chalane se pehle DATABASE KA BACKUP lein (python manage.py backup_db).
  * Sab kuch ek hi transaction.atomic mein: koi bhi ghalti ho to poora kaam wapas (kuch nahi hata).
  * Delete signals band rehte hain, taake purane signals stock / cash dobara na hilayein.
"""
from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, OperationalError, ProgrammingError, connection, transaction
from django.db.models import ProtectedError, RestrictedError, signals

APP = 'app'

# group -> model names (sirf transactions; master data is mein nahi). Jo naam project mein na mile woh chhor diya jata hai.
GROUPS = {
    'sales': [
        'SaleItemBatchUsage', 'SalePayment', 'SaleItem', 'SaleRetrnItem', 'SaleRetrn', 'Sale',
        'SaleQuotationItem', 'SaleQuotation', 'SaleRangeReport',
        'DeliveryChallanItem', 'DeliveryChallan', 'SaleOrderItem', 'BigVehicleOffer', 'SaleOrder',
        'EmiPayment', 'SaleInstallment', 'InstallmentPlan', 'CustomerPayment',
    ],
    'purchases': [
        'PurchaseRetrnItem', 'PurchaseRetrn', 'PurchaseItem', 'Purchase',
        'PurchaseQuotationItem', 'PurchaseQuotation', 'GoodsReceivedItem', 'GoodsReceivedNote',
        'PurchaseOrderItem', 'PurchaseOrder', 'VendorPayment',
    ],
    'orders': [   # online / customer portal orders aur unse jude hisaab
        'OrderStatusHistory', 'OrderChatMessage', 'OrderDispute', 'OrderReview', 'OrderTracking', 'DeliveryInfo',
        'DeliveryFeedback', 'DispatchAttempt', 'DeliveryFailure', 'OrderDeal', 'CustomerOrderItem', 'CustomerOrder',
        'RiderSettlement', 'RiderTip', 'RiderPayoutRequest', 'VendorPayout', 'VendorPayoutRequest',
        'CouponRedemption', 'WalletTransaction', 'WalletTopUp', 'LoyaltyTransaction',
    ],
    'cash': [     # cash, accounting, kharche, qarz
        'CashTransaction', 'ShiftCashMovement', 'CashierShift', 'DailyClosingExpense', 'DailyClosing',
        'JournalEntryItem', 'JournalEntry', 'LedgerEntry', 'GLPosting', 'TrialBalance', 'FinancialStatement',
        'ExpenseApprovalHistory', 'ExpenseClaim', 'Expense', 'BudgetTransaction',
        'LoanGivenPayment', 'LoanGiven', 'LoanReturn', 'Loan', 'Debt', 'Saving', 'EmergencyFundTransaction',
        'MonthlyClosing', 'Payroll',
    ],
    'inventory': [   # stock ki harkat (products / warehouses / units wahin rehte hain)
        'StoreIssueBatchUsage', 'StoreIssueItem', 'StoreIssue', 'StoreIssueRequestItem', 'StoreIssueRequest',
        'StoreCountLine', 'StoreCount', 'StoreReturnBatch', 'StoreReturnLine', 'StoreReturn',
        'StoreTransferBatchUsage', 'StoreTransferItem', 'StoreTransfer', 'WarehouseTransfer',
        'StockAdjustmentItem', 'StockAdjustment', 'StockAuditItem', 'StockAudit', 'ExpiryWriteOff',
        'ProductionStockUpdate', 'ProductionReport', 'TransferOrder', 'ProductionOrder', 'PriceChangeLog',
        'StockBatch',
    ],
    'income': [   # Income Sources ki entries / cash / udhaar (IncomeSource khud rehta hai)
        'SourceDue', 'ParentDue', 'SourceCashTransaction', 'CashSourceShare', 'CashSourceTotal',
        'ServicePayment', 'ServiceIncome', 'SavingEntry', 'IncomeEntry',
    ],
    'shareholders': [   # shareholder cash / qarz / dividend ki harkat (Shareholder, Share rehte hain)
        'ShareholderCashTransaction', 'ShareholderDepositRequest', 'ShareholderWithdrawalRequest',
        'LoanPayment', 'ShareholderLoan', 'DividendPayment', 'DividendAllocation', 'Dividend',
        'BalanceDividendPayment', 'BalanceDividend', 'DRIPTransaction', 'ShareholderDiscountUsage',
        'ShareTransfer', 'ShareBuyback',
    ],
    'services': [
        'ServicePartUsage', 'ServiceProductUsed', 'ServiceTechnicianAssignment', 'ServiceFeedback',
        'ServiceAppointment', 'ServiceRequest', 'ServiceInventoryTransaction', 'ServiceInventoryStockAdjustment',
        'ServiceInventoryPODetail', 'ServiceInventoryPurchaseOrder',
    ],
}


def _model(name):
    try:
        return apps.get_model(APP, name)
    except LookupError:
        return None


def _model_with_table(name):
    m = _model(name)
    if m is None or m._meta.db_table not in set(connection.introspection.table_names()):
        return None
    return m


class Command(BaseCommand):
    help = 'Testing ke liye sirf transactions hata do (master data nahi). Default dry-run; asli ke liye --yes.'

    def add_arguments(self, parser):
        parser.add_argument('--yes', action='store_true', help='Asli delete (warna sirf dry-run).')
        parser.add_argument('--noinput', action='store_true', help='"DELETE" likhwaye baghair chalao.')
        parser.add_argument('--force-live', action='store_true', help='DEBUG=False (live server) par bhi chalne do.')
        parser.add_argument('--keep-stock', action='store_true', help='Inventory.stock ko 0 na karo.')
        parser.add_argument('--cash-balance', default='0', help='Main Cash is raqam par set karo (default 0).')
        parser.add_argument('--only', default='', help='Sirf yeh groups (comma se): ' + ', '.join(GROUPS))

    def handle(self, *args, **opts):
        from decimal import Decimal, InvalidOperation
        only = [g.strip() for g in opts['only'].split(',') if g.strip()]
        bad = [g for g in only if g not in GROUPS]
        if bad:
            raise CommandError('Galat group: %s. Sahi: %s' % (', '.join(bad), ', '.join(GROUPS)))
        try:
            cash_to = Decimal(str(opts['cash_balance']))
        except InvalidOperation:
            raise CommandError('--cash-balance mein sahi raqam likhein.')
        groups = only or list(GROUPS)
        full = not only                                    # balances tab hi reset hote hain jab sab groups hatein

        tables = set(connection.introspection.table_names())
        plan, missing, no_table = [], [], []
        for g in groups:
            for name in GROUPS[g]:
                m = _model(name)
                if m is None:
                    missing.append(name)
                    continue
                if m._meta.db_table not in tables:          # migration nahi chali: table hi nahi, chhor do
                    no_table.append(name)
                    continue
                plan.append((g, name, m))
        total = 0
        self.stdout.write(self.style.MIGRATE_HEADING('Transactions jo hatengi:'))
        for g, name, m in plan:
            n = m._base_manager.count()
            total += n
            if n:
                self.stdout.write('  [%-12s] %-34s %8d' % (g, name, n))
        self.stdout.write('  %s %d rows' % ('Kul:', total))
        if missing:
            self.stdout.write('  (project mein nahi mile, chhor diye: %s)' % ', '.join(missing))
        if no_table:
            self.stdout.write('  (database mein table nahi, chhor diye - migrate baqi hai: %s)' % ', '.join(no_table))
        resets = []
        if full or 'cash' in groups:
            resets.append('Main Cash (CashBalance) = %s' % cash_to)
        if full or 'income' in groups:
            resets.append('Child cash (SourceCash) = 0')
        if (full or 'inventory' in groups or 'sales' in groups or 'purchases' in groups) and not opts['keep_stock']:
            resets.append('Inventory stock = 0 (--keep-stock se bachayein)')
        if full or 'shareholders' in groups:
            resets.append('Shareholder cash balances = 0')
        self.stdout.write(self.style.MIGRATE_HEADING('Balances jo reset hongi:'))
        for r in resets:
            self.stdout.write('  - ' + r)

        if not opts['yes']:
            self.stdout.write(self.style.WARNING('\nDRY-RUN: kuch nahi hata. Asli ke liye --yes lagayein (pehle backup lein).'))
            return
        if not settings.DEBUG and not opts['force_live']:
            raise CommandError('DEBUG=False (live server lagta hai) - inkaar. Sach mein chahiye to --force-live lagayein.')
        if not opts['noinput']:
            self.stdout.write(self.style.ERROR('\nYeh transactions hamesha ke liye hat jayengi. Backup le liya?'))
            if input('Jari rakhne ke liye DELETE likhein: ').strip() != 'DELETE':
                self.stdout.write('Cancel - kuch nahi hata.')
                return

        deleted = self._delete_all(plan)
        self._reset_balances(groups, full, cash_to, opts['keep_stock'])
        self.stdout.write(self.style.SUCCESS('\nHo gaya: %d rows hatin, balances reset. Master data salamat hai.' % deleted))

    # ------------------------------------------------------------------------------------------------
    def _delete_all(self, plan):
        """Sab ek atomic mein. Delete signals band. Protected / FK ki wajah se jo na hate use agle round mein dobara."""
        saved = {}
        for sig in (signals.pre_delete, signals.post_delete):
            saved[sig] = list(sig.receivers)
            sig.receivers = []
            sig.sender_receivers_cache.clear()
        deleted = 0
        try:
            with transaction.atomic():
                pending = [m for _g, _n, m in plan]
                for _round in range(8):
                    if not pending:
                        break
                    retry, last_err = [], None
                    for m in pending:
                        try:
                            with transaction.atomic():           # savepoint: ek model fail ho to baqi chalte rahein
                                n, _per = m._base_manager.all().delete()
                            deleted += n
                        except (OperationalError, ProgrammingError) as exc:
                            if 'no such table' in str(exc).lower() or 'does not exist' in str(exc).lower():
                                self.stdout.write(self.style.WARNING('  chhora %s: %s' % (m.__name__, exc)))
                                continue
                            raise
                        except (ProtectedError, RestrictedError, IntegrityError) as exc:
                            retry.append(m)
                            last_err = exc
                    if len(retry) == len(pending):
                        raise CommandError('Yeh hat nahi sake (kisi master data se juray hain): %s. Aakhri error: %s. '
                                           'Kuch nahi hata.' % (', '.join(m.__name__ for m in retry), last_err))
                    pending = retry
                if pending:
                    raise CommandError('Kuch models 8 rounds mein bhi nahi hate: %s' % ', '.join(m.__name__ for m in pending))
        finally:
            for sig, receivers in saved.items():
                sig.receivers = receivers
                sig.sender_receivers_cache.clear()
        return deleted

    def _reset_balances(self, groups, full, cash_to, keep_stock):
        with transaction.atomic():
            if full or 'cash' in groups:
                cb = _model_with_table('CashBalance')
                if cb is not None:
                    if cb.objects.exists():
                        cb.objects.update(balance=cash_to)
                    else:
                        cb.objects.create(balance=cash_to)
            if full or 'income' in groups:
                sc = _model_with_table('SourceCash')
                if sc is not None:
                    sc.objects.update(balance=0)
            if (full or {'inventory', 'sales', 'purchases'} & set(groups)) and not keep_stock:
                inv = _model_with_table('Inventory')
                if inv is not None:
                    inv.objects.update(stock=0, reserved_stock=0)
            if full or 'shareholders' in groups:
                scb = _model_with_table('ShareholderCashBalance')
                if scb is not None and any(f.name == 'balance' for f in scb._meta.get_fields()):
                    scb.objects.update(balance=0)
