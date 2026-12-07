import importlib.util
from decimal import Decimal as D

spec = importlib.util.spec_from_file_location(
    'sc', __file__.replace('tests/test_source_cash_pure.py', 'app/utils/source_cash.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

# cash aaya / gaya
assert m.next_balance(D('0'), D('15000'), True) == D('15000.00')
assert m.next_balance(D('15000'), D('10000'), False) == D('5000.00')
assert m.next_balance('5000', '5000', False) == D('0.00')              # poora nikalna theek, minus nahi

# kam paise par roko (D1)
for bal, amt in ((D('0'), D('1')), (D('5000'), D('5000.01')), (D('3'), D('10'))):
    try:
        m.next_balance(bal, amt, False)
    except ValueError as e:
        assert str(e) == 'insufficient'
    else:
        raise AssertionError('should refuse')

# zero / minus / bekar raqam
for bad in (D('0'), D('-5')):
    try:
        m.next_balance(D('100'), bad, True)
    except ValueError:
        pass
    else:
        raise AssertionError('zero or negative amount must be refused')
for bad in ('abc', None, ''):
    try:
        m.money(bad)
    except ValueError:
        pass
    else:
        raise AssertionError('bad number must be refused')

# paisa tak
assert m.money('10.005') == D('10.01') or m.money('10.005') == D('10.00')
assert m.money(5) == D('5.00')

# plan ki misaal: 15,000 bikri aaye, 10,000 lagat wapas jaye, 5,000 profit bacha
b = m.next_balance(D('0'), D('15000'), True)
b = m.next_balance(b, D('10000'), False)
assert b == D('5000.00')
# phir apne paise se 1,000 ki khareed
assert m.next_balance(b, D('1000'), False) == D('4000.00')

# labels
for key in ('entries', 'sales', 'sale_refund', 'purchase', 'saving', 'due_repay', 'opening'):
    assert key in m.LABELS and m.LABELS[key]
print('OK')

# ---- Step 4: error_text
class _V(Exception):
    messages = ['Is child ke cash mein kam paise hain.']
assert m.error_text(_V()) == 'Is child ke cash mein kam paise hain.'
assert m.error_text(ValueError('x')) == 'x'

# ---- Step 5: entry_moves - daily entry ke cash harkat
T, F = True, False
assert m.entry_moves(D('2000'), D('500')) == [(D('1500.00'), T, T)]                       # income 2000, kharcha 500 -> pocket +1500
assert m.entry_moves(D('2000'), D('500'), reverse=True) == [(D('1500.00'), F, T)]         # delete -> pocket -1500
assert m.entry_moves(D('300'), D('1000')) == [(D('700.00'), F, T)]                        # kharcha zyada -> pocket se nikle
assert m.entry_moves(D('300'), D('1000'), reverse=True) == [(D('700.00'), T, T)]
assert m.entry_moves(D('500'), D('500')) == [] and m.entry_moves(None, None) == []        # farq 0 -> kuch nahi
# 'Parent ke paise se': income pocket mein, kharcha main cash se
assert m.entry_moves(D('2000'), D('500'), True) == [(D('2000.00'), T, T), (D('500.00'), F, F)]
assert m.entry_moves(D('2000'), D('500'), True, reverse=True) == [(D('500.00'), T, F), (D('2000.00'), F, T)]
assert m.entry_moves(D('0'), D('500'), True) == [(D('500.00'), F, F)]                     # sirf kharcha: poora main se
assert m.entry_moves(D('0'), D('500'), True, reverse=True) == [(D('500.00'), T, F)]
# aage + peeche = kuch nahi badla (total barabar)
for inc, exp, par in ((D('2000'), D('500'), F), (D('2000'), D('500'), T), (D('10'), D('90'), F), (D('0'), D('7'), T)):
    net = lambda mv: sum((a if t else -a) for a, t, _u in mv)
    assert net(m.entry_moves(inc, exp, par)) + net(m.entry_moves(inc, exp, par, reverse=True)) == 0
print('entry_moves ok')

# ---- Step 6: auto wapsi ki raqam (D2) aur wapsi kahan jaye (D3)
assert m.repay_amount(D('10000'), D('15000'), D('10000')) == D('10000.00')       # misaal: pocket mein kafi hai
assert m.repay_amount(D('10000'), D('3000'), D('10000')) == D('3000.00')         # pocket mein 3,000 -> sirf 3,000, 7,000 dena baqi
assert m.repay_amount(D('0'), D('15000'), D('10000')) == D('0.00')               # dobara sync: repayable 0 -> kuch double nahi
assert m.repay_amount(D('10000'), D('0'), D('10000')) == D('0.00')               # pocket khali
assert m.repay_amount(D('10000'), D('15000'), D('4000')) == D('4000.00')         # baqi dena se zyada kabhi nahi
assert m.repay_amount(D('-5'), D('15000'), D('4000')) == D('0.00')
assert m.repay_destination(False) == 'main' and m.repay_destination(True) == 'pocket'
# page 1 ki poori misaal (sirf hisaab): main 100000 -> 90000 (purchase) ; bikri 15000 child pocket ; wapsi 10000
main, pocket, due = D('100000'), D('0'), D('0')
main -= D('10000'); due += D('10000')                                            # parent ke paise se maal
pocket = m.next_balance(pocket, D('15000'), True)                                # cash bikri
back = m.repay_amount(D('10000'), pocket, due)                                   # auto wapsi
pocket = m.next_balance(pocket, back, False); main += back; due -= back
assert (main, pocket, due) == (D('100000'), D('5000.00'), D('0.00'))
print('step6 pure ok')
