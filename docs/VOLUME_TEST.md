# Volume test (2026-12-22, test machine, 1,000 default) - RAN
1,000 products, customers, vendors, purchases, sales, expenses. Performance target nahi diya gaya: 'no target given'.

| Page | Time |
|---|---|
| Products list | 1.74 s |
| Products search | 0.74 s |
| Customers list / search | 0.06 s / 0.06 s |
| Purchases / Sales list | 0.07 s / 0.07 s |
| Inventory | 0.53 s |
| Expenses list | 0.03 s |
| Sales report | 0.20 s |
| Trial balance / Profit-loss / Balance sheet | 0.05 / 0.04 / 0.06 s |
| General ledger | 1.26 s (page 4.5 MB) |
| Products CSV export | 0.05 s |
| 1 nayi purchase | 0.07 s |

Totals sahi: payable 1,000,000; receivable 300,000; inventory 800,000; COGS 200,000; debit = credit = 1,500,000.
Backup (--no-cloud), verify, restore: PASS.
NOT TESTED: search ke nateeje aur pagination ki durusti, edit/delete, shareholders, loans, payroll, riders, vendor portal,
wholesale, mobile apps, Google Drive upload. Expenses 'paid' nahi the, is liye un ki ledger entry check nahi hui.
Seed: tools/seed_all.py (sirf 'test' naam wale folder mein chalta hai; dusre folder mein inkaar RAN).

## Vendor profit feature (2026-12-22) - RAN
1,000 vendor items, purchases, sales, expenses (seed: tools/seed_all.py, 228 s). Performance target: no target given.

| Page | Time | Size | DB queries |
|---|---|---|---|
| Vendor dashboard | 1.11 s | 1.6 MB | 167 |
| Meri Purchase (pehla aur 20wan page) | 0.12 s | 166 KB | 31 |
| Mera Kharch | 0.04 s | 118 KB | 30 |
| Mera Profit (1,000 items ek page par) | 0.14 s | 233 KB | 38 |
| Profit CSV | 0.05 s | 44 KB | 19 |
| Statements | 0.20 s | 95 KB | 184 |
| 1 nayi purchase | 0.03 s | | |

Haath se milaya: share 360,000 (400,000 - 10% commission; statement se match); khareed 200,000; kharch 10,000;
profit 150,000; debit = credit = 2,260,000.
NOT TESTED: phone / browser par shakal, ek saath kai users, PostgreSQL, asli server.

## FIX MAJOR ke baad (1,000 entries, test machine, RAN)
Business ratios 0.53s, vendor pricing export 0.62s, BI 0.95s, yearly summary 0.76s. Page ke numbers fix se pehle jaise.
Ab bhi 1 second se upar: accounts/ledger (7 MB), admin dashboard, ceo, kuch admin "add" forms. Target nahi diya gaya.

## FIX MAJOR 2 (1,000 entries, test machine, RAN)
Balances: bulk aur model method 1,003 customer / 1,004 vendor par barabar. customers 0.9s, vendors 0.2s,
vendor-wise 0.4s, business ratios 0.5s, BI 2.1s, pricing export 1.0s.

## 27 Dec 2026 (1,000 entries, test machine, RAN)
Reports dashboard 0.53s, sales report 0.22s, sale list 0.06s, admin rider page 200. Target nahi diya gaya.

## FIX PICKUP (27 Dec 2026, test machine, RAN)
`check_pickup_noshow` 1,000 tayyar pickup orders: pehli dafa 4.0s (1,000 reminders), dobara 2.1s.

## FIX MINOR (28 Dec 2026) - RAN
1,000 wali test copy par tamam GET pages (admin, vendor, bina login): koi 500 nahi; bina tarteeb wali list 0.
General ledger (3,000 entries): 682 KB; "Show all" 9,373 KB.
