import importlib.util
from decimal import Decimal as D

spec = importlib.util.spec_from_file_location(
    'cs', __file__.replace('tests/test_cash_source_pure.py', 'app/utils/cash_source.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

# sign follows the main cash direction
assert m.signed('sale', D('5')) == 5 and m.signed('deposit', 5) == 5 and m.signed('opening', 5) == 5
assert m.signed('purchase', D('5')) == -5 and m.signed('withdraw', 5) == -5 and m.signed('expense', 5) == -5

# split by weight, exact to the paisa
a = m.allocate(D('100'), {1: D('1'), 2: D('1'), 3: D('1')})
assert sum(a.values()) == D('100.00') and sorted(a.values()) == [D('33.33'), D('33.33'), D('33.34')]
a = m.allocate(D('1000'), {1: D('300'), 2: D('700')})
assert a == {1: D('300.00'), 2: D('700.00')}

# Common (None) takes its share of the weight, and shares_for leaves it out
a = m.allocate(D('100'), {1: D('50'), None: D('50')})
assert a == {1: D('50.00'), None: D('50.00')}
assert m.shares_for(D('100'), {1: D('50'), None: D('50')}) == {1: D('50.00')}

# nothing to go by -> everything stays Common; zero amount -> nothing
assert m.allocate(D('10'), {}) == {None: D('10.00')}
assert m.allocate(D('10'), {1: D('0'), 2: D('-3')}) == {None: D('10.00')}
assert m.allocate(D('0'), {1: D('5')}) == {}
assert m.shares_for(D('10'), {}) == {}

# tiny amount: the lost paisa is not lost
a = m.allocate(D('0.01'), {1: D('1'), 2: D('1')})
assert sum(a.values()) == D('0.01')

# a refund is the mirror image of the receipt: same weights, opposite sign -> back to zero
got = m.shares_for(D('250'), {1: D('2'), 2: D('3')})
back = m.shares_for(D('250'), {1: D('2'), 2: D('3')})
for sid in got:
    assert m.signed('sale', got[sid]) + m.signed('withdraw', back[sid]) == 0
print('OK')

# ---- Step 2: split_shares - child ka hissa pocket, baqi main cash
D_ = D
mp, ch = m.split_shares(D_('15000'), {7: D_('15000')}, {7})                 # poori sale child ki
assert mp == 0 and ch == {7: D_('15000')}
mp, ch = m.split_shares(D_('10000'), {7: D_('5000'), 1: D_('5000')}, {7})   # aadha child, aadha root
assert mp == D_('5000') and ch == {7: D_('5000')}
mp, ch = m.split_shares(D_('100'), {1: D_('100')}, {7})                     # sirf root -> sab main
assert mp == D_('100') and ch == {}
mp, ch = m.split_shares(D_('100'), None, {7})                               # shares nahi -> sab main
assert mp == D_('100') and ch == {}
mp, ch = m.split_shares(D_('100'), {7: D_('60'), 8: D_('60')}, {7, 8})      # zyada ho to amount par cap
assert mp == 0 and sum(ch.values()) == D_('100') and ch[7] == D_('60') and ch[8] == D_('40')
mp, ch = m.split_shares(D_('100'), {7: D_('0'), 8: D_('-5'), None: D_('9')}, {7, 8})   # zero / minus / None chhor do
assert mp == D_('100') and ch == {}
mp, ch = m.split_shares(D_('33.33'), {7: D_('11.11'), 8: D_('11.11'), 1: D_('11.11')}, {7, 8})
assert mp == D_('11.11') and sum(ch.values()) + mp == D_('33.33')           # paisa-paisa barabar
print('split_shares ok')

# ---- Step 3: cash_plan - sale ka cash: child pocket / main
kids = {7}
assert m.cash_plan(D_('15000'), {7: D_('15000')}, kids) == (0, {7: D_('15000.00')})          # child ki poori cash sale
assert m.cash_plan(D_('0'), {7: D_('15000')}, kids) == (0, {})                               # udhaar sale: kuch nahi
mp, ch = m.cash_plan(D_('10000'), {7: D_('3000'), 1: D_('7000')}, kids)                      # mixed bill
assert mp == D_('7000.00') and ch == {7: D_('3000.00')}
assert m.cash_plan(D_('500'), {None: D_('500')}, kids) == (D_('500'), {})                    # bina source -> main (D7)
mp, ch = m.cash_plan(D_('100'), {7: D_('1'), 1: D_('1'), 8: D_('1')}, {7, 8})                 # 3 tukray, paisa-paisa
assert mp + sum(ch.values()) == D_('100')
mp, ch = m.cash_plan(D_('3000'), {7: D_('15000')}, kids)                                     # refund 3,000 -> pocket
assert mp == 0 and ch == {7: D_('3000.00')}
print('cash_plan ok')

# ---- Step 4: purchase - 'Parent ke paise se' items main cash se, baqi child pocket se
kids = {7}
w = m.weights_from_items([(1, 7, D_('10000'))], set())                       # child apne paise se
assert w == {7: D_('10000')} and m.cash_plan(D_('10000'), w, kids) == (0, {7: D_('10000.00')})
w = m.weights_from_items([(1, 7, D_('10000'))], {1})                         # poora 'Parent ke paise se'
assert w == {None: D_('10000')} and m.cash_plan(D_('10000'), w, kids) == (D_('10000'), {})
w = m.weights_from_items([(1, 7, D_('5000')), (2, 7, D_('5000'))], {2})      # mixed: aadha tick
assert w == {7: D_('5000'), None: D_('5000')}
assert m.cash_plan(D_('10000'), w, kids) == (D_('5000.00'), {7: D_('5000.00')})
mp, ch = m.cash_plan(D_('4000'), w, kids)                                    # partial payment bhi barabar batti
assert mp == D_('2000.00') and ch == {7: D_('2000.00')}
assert m.combine_shares([{7: D_('1')}, {7: D_('2'), 8: D_('3')}, None]) == {7: D_('3'), 8: D_('3')}
# partial parent: item 10000, parent se sirf 4000 -> baqi 6000 source ke pocket se
w = m.weights_from_items([(1, 7, D_('10000'))], parent_amounts={1: D_('4000')})
assert w == {None: D_('4000'), 7: D_('6000')}
assert m.cash_plan(D_('10000'), w, kids) == (D_('4000.00'), {7: D_('6000.00')})
print('purchase plan ok')
