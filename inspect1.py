from app.models import Sale, SaleRetrn, SaleItem, CashBalance, CashTransaction
s = Sale.objects.get(pk=1)
print('SALE', s.pk, s.bill_no, s.sale_date, 'paid', s.paid)
for i in SaleItem.objects.filter(sale=s):
    print('  item', i.product.name, i.qty, i.total_amt)
for r in SaleRetrn.objects.filter(sale=s):
    print('RETURN', r.pk, r.bill_no, r.sale_return_date, '|', r.notes)
    for it in r.return_items.all():
        print('  ritem', it.product.name, it.qty)
print('ALL RETURNS', SaleRetrn.objects.count())
print('CASH', CashBalance.objects.first().balance)
for t in CashTransaction.objects.order_by('-id')[:8]:
    print('  cash', t.id, t.transaction_type, t.amount, t.description)
