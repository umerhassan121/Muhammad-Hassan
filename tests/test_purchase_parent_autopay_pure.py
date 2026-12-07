"""Purchase: "Parent ke paise se" tick -> bill vendor ko paid (vendor ka outstanding nahi banta). Django ke baghair.

Server (parent_autopay_amount) aur form (JS applyParentAutoPay) dono isi qaide par chalte hain:
parent ka hissa > 0 ho to poora bill cash se paid; parent ka hissa Main Cash se, baqi source ke pocket se."""
import importlib.util
from decimal import Decimal as D

ROOT = __file__.replace('tests/test_purchase_parent_autopay_pure.py', '')


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT + rel)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


ps = load('ps_', 'app/utils/purchase_source_cash.py')
cs = load('cs_', 'app/utils/cash_source.py')
sc = load('sc_', 'app/utils/source_cash.py')


def rows(*items):                       # (amount, ticked) -> [(key, amount, ticked)]
    return [(i, D(a), t) for i, (a, t) in enumerate(items)]


# 1) child ka cash kam, item tick -> poora bill paid
assert ps.parent_autopay([(rows((1000, True)), D(0))], D(1000)) == 1000
# 2) child ka cash kafi -> parent se kuch nahi -> auto-pay nahi (pehle jaisa, credit ho sakta hai)
assert ps.parent_autopay([(rows((1000, True)), D(5000))], D(1000)) == 0
# 3) tick nahi -> auto-pay nahi
assert ps.parent_autopay([(rows((1000, False)), D(0))], D(1000)) == 0
# 4) aadha cash, aadha parent: 600 cash, bill 1000, tick -> parent 400 -> poora bill (1000) paid
assert ps.parent_autopay([(rows((1000, True)), D(600))], D(1000)) == 1000
# 5) do items, sirf ek tick, kami tick wale se poori NAHI hoti (cash 0, kami 1000 > tick 700) -> auto-pay nahi
assert ps.parent_autopay([(rows((700, True), (300, False)), D(0))], D(1000)) == 0
# 5b) wahi, lekin cash 300: kami 700 = tick 700 -> poori ho gayi -> bill paid
assert ps.parent_autopay([(rows((700, True), (300, False)), D(300))], D(1000)) == 1000
# 5c) tick kiye hue source ka kaam chal jaye, lekin doosre (bina tick) source ka cash kam -> auto-pay nahi
assert ps.parent_autopay([(rows((1000, True)), D(0)), (rows((500, False)), D(100))], D(1500)) == 0
# 6) koi child source nahi (sirf parent source ke items) -> khali list -> 0
assert ps.parent_autopay([], D(1000)) == 0
# 7) do sources: ek mein parent ka hissa -> poora bill (dono source) paid
assert ps.parent_autopay([(rows((1000, True)), D(0)), (rows((500, False)), D(500))], D(1500)) == 1500


# ---- poora hisaab: Main Cash + child pocket + ParentDue + vendor outstanding
class Shop:
    def __init__(self, main, pocket, kid=7, parent=1, parent_share=None):
        self.main, self.pocket, self.kid, self.due = D(main), D(pocket), kid, D(0)
        self.parent = parent
        self.parent_share = D(main if parent_share is None else parent_share)   # parent source ka apna cash (Main Cash mein hissa)
        self.paid, self.total = D(0), D(0)

    def purchase(self, items, ticked, credit_mode_ignored=True):
        """items = [amount]; ticked = [bool]. Server jaisa: parent ka hissa, auto-pay, phir cash taqseem."""
        total = sum(D(a) for a in items)
        r = [(i, D(a), t) for i, (a, t) in enumerate(zip(items, ticked))]
        parts = ps.parent_portions(r, self.pocket)
        auto = ps.parent_autopay([(r, self.pocket)], total)
        cash_used = max(D(0), auto)                       # user ne credit chuna tha (cash_used 0), phir bhi
        self.total = total
        self.paid = cash_used
        # weights: parent ka hissa None (main), baqi source
        w = cs.weights_from_items([(i, self.kid, D(a)) for i, a in enumerate(items)], parent_amounts=parts,
                                  parent_sources={i: self.parent for i in range(len(items))})
        main_part, kids = cs.cash_plan(cash_used, w, {self.kid})
        shares = cs.shares_for(cash_used, w)                  # {source: part} - update_balance ko yehi jata hai
        from_parent = shares.get(self.parent, D(0))
        assert self.main - main_part >= 0 and self.pocket - kids.get(self.kid, D(0)) >= 0, 'Insufficient cash'
        assert from_parent <= self.parent_share, 'parent ke cash mein kam'
        self.parent_share -= from_parent
        self.main -= main_part
        self.pocket -= kids.get(self.kid, D(0))
        self.due += sum(parts.values(), D(0))
        return main_part, kids.get(self.kid, D(0))

    def vendor_outstanding(self):
        return self.total - self.paid


# user ka case: child ka cash 0, bill 10,000 parent ke paise se -> vendor outstanding 0, main se 10,000 kata
s = Shop(100000, 0)
m, k = s.purchase([10000], [True])
assert (s.main, s.pocket, s.due, s.vendor_outstanding()) == (90000, 0, 10000, 0)

# child ke paas 4,000, bill 10,000 tick -> parent 6,000 (main), pocket 4,000; outstanding 0; dena 6,000
s = Shop(100000, 4000)
s.purchase([10000], [True])
assert (s.main, s.pocket, s.due, s.vendor_outstanding()) == (94000, 0, 6000, 0)

# tick nahi aur cash kam: pehle jaisa (auto-pay nahi) -> credit, outstanding poora
s = Shop(100000, 0)
s.purchase([10000], [False])
assert (s.main, s.pocket, s.due, s.vendor_outstanding()) == (100000, 0, 0, 10000)

# child ka cash kafi, tick kiya -> parent se kuch nahi, auto-pay nahi (bill credit par rehta hai jaise user ne chuna)
s = Shop(100000, 20000)
s.purchase([10000], [True])
assert (s.main, s.pocket, s.due, s.vendor_outstanding()) == (100000, 20000, 0, 10000)

# do items, ek tick, kami poori nahi (cash 100): auto-pay nahi, bill credit rehta hai, parent ka dena 700 likha jata hai
s = Shop(100000, 100)
s.purchase([700, 300], [True, False])
assert s.due == 700 and s.vendor_outstanding() == 1000 and (s.main, s.pocket) == (100000, 100)

# do items, ek tick, kami poori (cash 300): parent 700, apna 300 -> poora bill paid
s = Shop(100000, 300)
s.purchase([700, 300], [True, False])
assert (s.main, s.pocket, s.due, s.vendor_outstanding()) == (99300, 0, 700, 0)


# ---- parent ka paisa PARENT source ke hissay se kate (Common se nahi)
w = cs.weights_from_items([(1, 7, D(10000))], parent_amounts={1: D(6000)}, parent_sources={1: 1})
assert w == {1: D(6000), 7: D(4000)}                      # parent source 1 ke naam par 6000, child ke apne 4000
assert cs.shares_for(D(10000), w) == {1: D(6000), 7: D(4000)}
w_old = cs.weights_from_items([(1, 7, D(10000))], parent_amounts={1: D(6000)})
assert w_old == {None: D(6000), 7: D(4000)}               # purana (bina parent_sources) tareeqa waisa hi

s = Shop(100000, 4000, parent_share=70000)               # parent source ke paas 70,000 (baqi 30,000 doosron/Common ka)
s.purchase([10000], [True])
assert (s.main, s.pocket, s.parent_share, s.due, s.vendor_outstanding()) == (94000, 0, 64000, 6000, 0)

# parent ke paas bill se kam: katauti refuse (server pehle hi message deta hai)
s = Shop(100000, 0, parent_share=5000)
try:
    s.purchase([10000], [True])
except AssertionError as e:
    assert 'parent ke cash mein kam' in str(e)
else:
    raise AssertionError('parent ke cash se zyada nahi kat sakta')
assert (s.main, s.parent_share) == (100000, 5000)

print('ok')
