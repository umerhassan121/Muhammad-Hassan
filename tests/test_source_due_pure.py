"""Part B (Step 11) - SourceDue ka pure hisaab aur transfer_cash ke pure helpers. Django ke baghair."""
import importlib.util
from decimal import Decimal as D

ROOT = __file__.replace('tests/test_source_due_pure.py', '')


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT + rel)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


sd = load('sd_', 'app/utils/source_due.py')
sc = load('sc_', 'app/utils/source_cash.py')

A, B, C = 1, 2, 3
# ---- balance(): 2 lend, 1 repay (B ne A se 2,000 aur 1,500 liye, 2,000 wapas diye)
rows = [(A, B, 'lend', D('2000')), (A, B, 'lend', D('1500')), (A, B, 'repay', D('2000'))]
assert sd.balance(rows) == {(A, B): D('1500.00')}
assert sd.pair_balance(rows, A, B) == D('1500.00') and sd.pair_balance(rows, B, A) == D('0')
assert sd.owed_by(rows, B) == {A: D('1500.00')} and sd.owed_by(rows, A) == {}
assert sd.owed_to(rows, A) == {B: D('1500.00')} and sd.owed_to(rows, B) == {}
assert sd.totals(rows) == (D('1500.00'), D('1500.00'))

# ---- poora wapas -> jora gayab; alag jore alag
rows = [(A, B, 'lend', 2000), (A, B, 'repay', 2000), (C, B, 'lend', 700), (B, A, 'lend', 100)]
assert sd.balance(rows) == {(C, B): D('700.00'), (B, A): D('100.00')}
assert sd.owed_by(rows, B) == {C: D('700.00')} and sd.owed_by(rows, A) == {B: D('100.00')}
assert sd.owed_to(rows, B) == {A: D('100.00')}
assert sd.totals([]) == (D('0'), D('0'))

# ---- galat kind / raqam
for bad in (lambda: sd.signed('gift', 5), lambda: sd.signed('lend', 'abc')):
    try:
        bad()
    except ValueError:
        pass
    else:
        raise AssertionError('refuse hona chahiye')

# ---- jora (D8/D13): sibling, child->parent theek parent<->child aur Common/khud nahi
po = {1: None, 2: 1, 3: 1, 4: 2}
assert sd.pair_error(2, 3, po) == ''                   # sibling
assert sd.pair_error(4, 3, po) == ''                   # grandchild <-> sibling of parent
assert sd.pair_error(4, 1, po) == ''                   # grandchild <-> grandparent: ParentDue sirf direct parent ka
assert 'Parent ka paisa' in sd.pair_error(1, 2, po) and 'Parent ka paisa' in sd.pair_error(2, 1, po)
assert 'ek hi' in sd.pair_error(2, 2, po)
assert 'Common' in sd.pair_error(None, 2, po) and 'Common' in sd.pair_error(2, 0, po)

# ---- wapsi (D10): <= baqi dena aur <= lene wale ka cash
assert sd.repay_limit(D('2000'), D('3000')) == D('2000.00')
assert sd.repay_limit(D('2000'), D('500')) == D('500.00')
assert sd.repay_limit(D('2000'), D('-5')) == D('0.00')
assert sd.repay_error(D('2000'), D('2000'), D('3000')) == ''
assert sd.repay_error(D('5000'), D('2000'), D('9000')) == 'Sirf Rs. 2,000.00 dena baqi hai.'
assert 'cash mein Rs. 500.00 hi hain' in sd.repay_error(D('600'), D('2000'), D('500'))
assert sd.repay_error(D('0'), D('2000'), D('500')) != ''

# ---- delete (galti): hatane par baqi dena minus na ho
rows = [(A, B, 'lend', 2000), (A, B, 'repay', 1500), (A, B, 'lend', 300)]
assert sd.deletable(rows, 2) is True                   # aakhri udhaar hatao: 2000-1500 = 500 ok
assert sd.deletable(rows, 0) is False                  # pehla udhaar hatao: wapsi 1500 bina udhaar ke
assert sd.deletable(rows, 1) is True                   # wapsi hatana hamesha theek
assert sd.deletable([(A, B, 'lend', 5), (C, B, 'repay', 9)], 0) is True      # doosra jora asar nahi

# ---- transfer_route / origins / give_check (source_cash)
assert sc.transfer_route(True, True) == 'child_child' and sc.transfer_route(True, False) == 'child_root'
assert sc.transfer_route(False, True) == 'root_child' and sc.transfer_route(False, False) == 'root_root'
assert sc.transfer_origins('loan') == ('loan_out', 'loan_in')
assert sc.transfer_origins('loan_repay') == ('loan_repay_out', 'loan_repay_in')
try:
    sc.transfer_origins('gift')
except ValueError:
    pass
else:
    raise AssertionError('galat kind')
for o in sum(sc.TRANSFER_ORIGINS.values(), ()):
    assert o in sc.LABELS and len(o) <= 20              # ledger ka origin max_length=20
assert sc.give_check(D('5000'), D('2000')) is None and sc.give_check(D('2000'), D('2000')) is None
assert sc.give_check(D('1999.99'), D('2000')) == 'insufficient'

# ---- misaal 2 (Part B) pure simulation: A 5,000, B 0
cash = {A: D('5000'), B: D('0')}
ledger = []


def move(frm, to, amt, kind, row_kind):
    assert sc.give_check(cash[frm], amt) is None, 'insufficient'
    cash[frm] -= D(amt); cash[to] += D(amt)
    ledger.append((A, B, row_kind, D(amt)))


move(A, B, 2000, 'loan', 'lend')
assert (cash[A], cash[B], sd.pair_balance(ledger, A, B)) == (3000, 2000, 2000)
cash[B] += D('1000')                                   # B ne maal bech kar 1,000 kamaye (profit) -> B 3,000
assert cash[B] == 3000
assert sd.repay_error(D('5000'), sd.pair_balance(ledger, A, B), cash[B]) != ''
move(B, A, 2000, 'loan_repay', 'repay')
assert (cash[A], cash[B], sd.pair_balance(ledger, A, B)) == (5000, 1000, 0)   # A ka asal wapas, 1,000 profit B ka

# ---- Step 13: screens ke helpers (summary / pairs / partners / banner_lines / LABELS)
rows = [(A, B, 'lend', 2000), (A, B, 'repay', 500), (C, B, 'lend', 700), (B, A, 'lend', 100)]
sm = sd.summary(rows, B)
assert sm['owed_by'] == [(A, D('1500.00')), (C, D('700.00'))] and sm['owed_by_total'] == D('2200.00')
assert sm['owed_to'] == [(A, D('100.00'))] and sm['owed_to_total'] == D('100.00')
sa = sd.summary(rows, A)
assert sa['owed_by'] == [(B, D('100.00'))] and sa['owed_to'] == [(B, D('1500.00'))]
empty = sd.summary([], A)
assert empty == {'owed_by': [], 'owed_by_total': D('0'), 'owed_to': [], 'owed_to_total': D('0')}
assert sd.pairs(rows) == [(A, B, D('1500.00')), (C, B, D('700.00')), (B, A, D('100.00'))]
assert sd.pairs([(A, B, 'lend', 5), (A, B, 'repay', 5)]) == []
po = {1: None, 2: 1, 3: 1, 4: 2}
assert sd.partners(3, [1, 2, 3, 4], po) == [2, 4]       # 1 = parent (ParentDue), 3 khud
assert sd.partners(1, [1, 2, 3, 4], po) == [4]          # 2, 3 child hain
assert sd.banner_lines(0, 0) == []
assert sd.banner_lines(D('2000'), 0) == ['Doosre sources ko Rs. 2,000.00 dena hai']
assert sd.banner_lines(0, D('1500')) == ['Doosron se Rs. 1,500.00 lena hai']
assert len(sd.banner_lines(D('1'), D('2'))) == 2
# ledger ke lafz (child pocket aur root hissa dono): Udhaar liya / diya, Wapsi mili / di
assert sc.LABELS['loan_in'] == 'Udhaar liya' and sc.LABELS['loan_out'] == 'Udhaar diya'
assert sc.LABELS['loan_repay_in'] == 'Udhaar ki wapsi mili' and sc.LABELS['loan_repay_out'] == 'Udhaar wapas kiya'
import re
_ics = open(ROOT + 'app/utils/income_cash_split.py').read()
for o in ('loan_in', 'loan_out', 'loan_repay_in', 'loan_repay_out', 'adjust'):
    assert "'%s':" % o in _ics, o                         # root source ke "hissa kahan se bana" mein bhi lafz hain

print('test_source_due_pure OK')
