import importlib.util, datetime
from decimal import Decimal as D

spec = importlib.util.spec_from_file_location(
    'pdr', __file__.replace('tests/test_parent_due_recovery_pure.py', 'app/utils/parent_due_recovery.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

d0 = datetime.date(2026, 11, 1)
def item(i, bought, due, sold, amt, profit, p='Urea'):
    return dict(id=i, date=d0, product=p, bought_qty=bought, due_amount=D(due), sold_qty=sold,
                sold_amount=D(amt), sold_profit=D(profit))

# 100 bags bought with parent's Rs 10,000 (cost 100 each); 60 sold for 7,200 -> profit 1,200
r = m.compute_recovery([item(1, 100, '10000', 60, '7200', '1200')], balance=D('10000'), repaid_total=D('0'))
assert r['recovered_cost'] == D('6000.00') and r['stock_cost'] == D('4000.00')
assert r['sold_amount'] == D('7200.00') and r['sold_profit'] == D('1200.00')
assert r['repayable'] == D('6000.00')                      # lagat wapas, munafa child ka
assert r['rows'][0]['status'] == 'part' and r['rows'][0]['left_qty'] == 40.0

# 2500 already repaid -> only 3500 more
r = m.compute_recovery([item(1, 100, '10000', 60, '7200', '1200')], D('7500'), D('2500'))
assert r['repayable'] == D('3500.00')

# nothing sold -> nothing repayable
r = m.compute_recovery([item(1, 100, '10000', 0, '0', '0')], D('10000'), D('0'))
assert r['repayable'] == 0 and r['rows'][0]['status'] == 'none'

# everything sold, balance smaller than cost recovered (repaid earlier) -> capped by balance
r = m.compute_recovery([item(1, 100, '10000', 100, '12000', '2000')], D('1000'), D('9000'))
assert r['repayable'] == D('1000.00') and r['rows'][0]['status'] == 'all'

# over-repaid / negative guard
r = m.compute_recovery([item(1, 100, '10000', 50, '6000', '1000')], D('5000'), D('9000'))
assert r['repayable'] == 0

# sold qty above bought is capped; zero bought is safe; two items add up; untracked is shown only
r = m.compute_recovery([item(1, 10, '1000', 12, '1500', '500'), item(2, 0, '0', 0, '0', '0', 'X')], D('1000'), D('0'), D('300'))
assert r['recovered_cost'] == D('1000.00') and r['untracked_use'] == D('300.00')
r = m.compute_recovery([item(1, 10, '1000', 5, '600', '100'), item(2, 20, '2000', 20, '2600', '600')], D('3000'), D('0'))
assert r['recovered_cost'] == D('2500.00') and r['repayable'] == D('2500.00') and r['sold_profit'] == D('700.00')

# empty
assert m.compute_recovery([], D('0'), D('0'))['repayable'] == 0

# Udhaar: 60 bags sold, but customers paid only 20 of them -> only 2,000 of the 6,000 cost is repayable
it = item(1, 100, '10000', 60, '7200', '1200'); it['recv_qty'] = 20
r = m.compute_recovery([it], D('10000'), D('0'))
assert r['recovered_cost'] == D('6000.00') and r['received_cost'] == D('2000.00') and r['credit_cost'] == D('4000.00')
assert r['repayable'] == D('2000.00')
# Whole sale on udhaar -> nothing repayable yet
it = item(1, 100, '10000', 60, '7200', '1200'); it['recv_qty'] = 0
assert m.compute_recovery([it], D('10000'), D('0'))['repayable'] == 0
# Customer pays later -> full 6,000 becomes repayable
it = item(1, 100, '10000', 60, '7200', '1200'); it['recv_qty'] = 60
assert m.compute_recovery([it], D('10000'), D('0'))['repayable'] == D('6000.00')
print('OK')
