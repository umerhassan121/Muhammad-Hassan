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
