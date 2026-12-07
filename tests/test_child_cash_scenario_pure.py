"""Step 9 - poori misaal (PDF page 1 aur Part A ki aakhri jaanch) start se akhir tak, Django ke baghair.

Chhota sa nakli (in-memory) hisaab: Main Cash + child pockets + ParentDue, sirf asli pure helpers se chalta hai
(cash_source.cash_plan / weights_from_items, source_cash.next_balance / repay_amount / repay_destination /
entry_moves, child_cash_migration.plan_moves)."""
import importlib.util
from decimal import Decimal as D

ROOT = __file__.replace('tests/test_child_cash_scenario_pure.py', '')


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT + rel)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


cs = load('cs_', 'app/utils/cash_source.py')
sc = load('sc_', 'app/utils/source_cash.py')
mg = load('mg_', 'app/utils/child_cash_migration.py')


class World:
    """Main Cash + child pockets + dena (ParentDue). Sab harkat wahi qaide istemal karti hain jo asli code mein hain."""

    def __init__(self, main, kids=(7,), parent_of=None):
        self.main, self.pocket, self.due = D(main), {k: D('0') for k in kids}, {k: D('0') for k in kids}
        self.kids = set(kids)
        self.parent_of = parent_of or {}

    def total(self):
        return self.main + sum(self.pocket.values(), D('0'))

    def cash(self, amount, inflow, weights):           # update_balance ka routing (Step 2)
        main_part, parts = cs.cash_plan(amount, weights, self.kids)
        new_main = self.main + main_part if inflow else self.main - main_part
        assert new_main >= 0, 'Insufficient cash'
        new_pockets = dict(self.pocket)
        for sid, p in parts.items():                   # pehle sab check, phir sab likho (atomic jaisa)
            new_pockets[sid] = sc.next_balance(new_pockets[sid], p, inflow)
        self.main, self.pocket = new_main, new_pockets

    def buy(self, sid, amount, parent_paid=False):
        w = cs.weights_from_items([(1, sid, amount)], parent_item_ids=[1] if parent_paid else ())
        self.cash(amount, False, w)
        if parent_paid:
            self.due[sid] += D(amount)

    def sell(self, sid, amount):
        self.cash(amount, True, {sid: D(amount)})

    def auto_repay(self, sid, repayable):
        amt = sc.repay_amount(repayable, self.pocket[sid], self.due[sid])
        if amt > 0:
            self.pocket[sid] = sc.next_balance(self.pocket[sid], amt, False)
            self.main += amt                            # D3: parent root hai -> main cash
            self.due[sid] -= amt
        return amt


# ---- page 1 ki misaal: 100,000 -> 90,000 -> 90,000 -> 100,000 ; child 0 -> 0 -> 15,000 -> 5,000 ; dena 10,000 -> 0
w = World(100000)
assert (w.main, w.pocket[7], w.due[7]) == (100000, 0, 0)
w.buy(7, 10000, parent_paid=True)
assert (w.main, w.pocket[7], w.due[7]) == (90000, 0, 10000)
w.sell(7, 15000)
assert (w.main, w.pocket[7], w.due[7]) == (90000, 15000, 10000)
assert w.auto_repay(7, 10000) == 10000                  # lagat wapas
assert (w.main, w.pocket[7], w.due[7]) == (100000, 5000, 0)
assert w.auto_repay(7, 10000) == 0                      # dobara sync - kuch double nahi
assert w.total() == 105000                              # kul dukaan cash: 100,000 + 5,000 profit

# ---- child apne paise se kharide: pocket se kate, main nahi
w2 = World(100000); w2.sell(7, 1000)
w2.buy(7, 1000)
assert (w2.main, w2.pocket[7]) == (100000, 0)

# ---- Aakhri jaanch #5: pocket se zyada khareedna -> saaf error, kuch nahi badalta
w3 = World(100000); w3.sell(7, 500)
before = (w3.main, dict(w3.pocket))
try:
    w3.buy(7, 600)
except ValueError as e:
    assert str(e) == 'insufficient'
else:
    raise AssertionError('pocket se zyada kharid rokni chahiye')
assert (w3.main, w3.pocket) == before

# ---- mixed purchase: aadha 'Parent ke paise se' aadha apne paise se
w4 = World(100000); w4.sell(7, 10000)
w4.cash(10000, False, cs.weights_from_items([(1, 7, 5000), (2, 7, 5000)], parent_item_ids=[1]))
w4.due[7] += 5000
assert (w4.main, w4.pocket[7], w4.due[7]) == (95000, 5000, 5000)

# ---- D2: pocket mein 3,000 aur repayable 10,000 -> sirf 3,000 wapas, 7,000 dena baqi
w5 = World(90000); w5.due[7] = D(10000); w5.pocket[7] = D(3000)
assert w5.auto_repay(7, 10000) == 3000
assert (w5.main, w5.pocket[7], w5.due[7]) == (93000, 0, 7000)
w5.sell(7, 7000)
assert w5.auto_repay(7, 7000) == 7000 and w5.due[7] == 0     # agli koshish par poora

# ---- D3: grandchild apne direct parent ko (parent child ho to uske pocket mein)
assert sc.repay_destination(True) == 'pocket' and sc.repay_destination(False) == 'main'

# ---- Aakhri jaanch #3: child ki daily entry income 2,000 expense 500 -> pocket +1,500, main same
w6 = World(100000)
for amount, to_cash, uses_source in sc.entry_moves(D(2000), D(500)):
    assert uses_source
    w6.cash(amount, to_cash, {7: amount})
assert (w6.main, w6.pocket[7]) == (100000, 1500)

# ---- customer ka udhaar sale (cash 0) -> pocket mein kuch nahi
w7 = World(100000); w7.sell(7, 0)
assert (w7.main, w7.pocket[7]) == (100000, 0)

# ---- Step 8: purane hisaab se naye mein; phir naya lenden - kul cash hamesha barabar
# purana: main 105,000 (child ka hissa 5,000) -> muntaqili -> main 100,000 + pocket 5,000
plan = mg.plan_moves(D(105000), {7: D(5000)}, {1: None, 7: 1})
w8 = World(plan['main_after'], kids=(7,)); w8.pocket[7] = plan['moves'][7]
assert w8.total() == 105000
w8.sell(7, 2000); w8.buy(7, 500)
assert (w8.main, w8.pocket[7], w8.total()) == (100000, 6500, 106500)

print('test_child_cash_scenario_pure OK')
