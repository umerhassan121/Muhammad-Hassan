# Progress

Steps: FIX BLOCKER aur FIX 2 (ledger) mukammal (ZIP diye). Jaanch ke steps 1-6 abhi baqi (0 of 6). User ne is step ko abhi accept nahi kiya.

## Baqi kaam
1. User ka kaam: license_private.key alag mehfooz rakhein; batayein purani MH.zip kisi ko gayi ya nahi.
2. User ka kaam: asli data par pehle backup, phir `post_ledger --backfill --dry-run`, `--backfill`, `--check`.
3. MAJOR 3: backup / Google Drive upload. FIX 3. NOT REQUESTED (still open).
4. MINOR 4: logs aur .bak files. FIX MINOR. NOT REQUESTED (still open).
5. Poori jaanch ho chuki (docs/PROJECT_CHECK.md). FIX 1 (notification) ho gaya; FIX 2 ho gaya; koi BLOCKER khula nahi (report ke mutabiq).
6. MAJOR: login IP, offer price, fail tests. FIX MAJOR.

Volume number: 1,000. Nayi report ke numbers docs/PROJECT_CHECK.md mein hain.

## FIX 2 (ledger)
Wajah: khata mapping (PostingRule) sirf hath se `post_ledger --setup` chalane par banti thi.
Fix: app/ledger/posting.py - zaroorat par default khate khud bante hain; purani mapping nahi badalti.
| Cheez | Pehle | Ab |
|---|---|---|
| Bina setup ke ledger tests (RAN, 31 tests) | 16 fail | 0 fail |
| Entries bina setup ke khate mein | nahi | haan |

## FIX BLOCKER
| Cheez | Pehle | Ab | Fayda |
|---|---|---|---|
| Delivered ZIP mein private key | thi | nahi | ZIP dene se key nahi jati |
| BLOCKER ginti (ZIP mein) | 1 | 0 | share ke qabil |

Expert scores: 5/10 (Senior, Architect, Strategist) wahi; in groups ka fix nahi manga gaya.
.github (deploy workflow) ZIP mein nahi tha, is liye dekha nahi.

## Checks (naye unzip se, RAN)
- license tests 25/25 pass, release ZIP tests 2/2 pass
- manage.py check: koi masla nahi; makemigrations: No changes detected
- ZIP ki kisi file mein private key nahi
- Poora test suite, volume test, apps, exe, Docker build: NOT RUN

## FIX 1 (notification email argument) - DONE (RAN)
Badli files: app/customer/store_orders.py (_notify), app/models/system/core.py (Notification.send). Migration nahi.
Nayi file: app/tests_suite/tests_notify_email.py. Default: email pehle ki tarah jati hai; email=False par sirf bell.
tests_rider_cash: 25 fail/error se 1 (login wali line phenkne wali copy mein band karke). Woh 1 pehle bhi fail tha.
Asli code par tests_rider_cash ke 17 errors abhi masla 3 (login record) se hain.

## FIX 2 (support ticket) - DONE (RAN)
app/customer/vendor_support.py mein open_count(): band na hone wale ticket (open + answered) ginta hai, limit 5.
Test: tests_vendor_support 8/8 (pehle 6 open_count error). Migration nahi.

## Vendor profit feature (CHANGE REQUEST, user ne GO likha)
Step 1 of 4: purchase entry + supplier - bana. Baqi: 2 kharch, 3 profit report + CSV, 4 volume test (1,000).
Tay: purchase se stock khud barhta hai; qeemat average; sirf owner. Sirf web.
Nayi table: VendorPurchase (migration 0153). Page: /shop/vendor/purchases/
Cancel stock ko FIFO se (sab se purane batch se) kam karta hai; bik chuka maal ho to cancel refuse.

Step 2 of 4: kharch entry - bana (user ne Step 1 accept kiya). Nayi table VendorExpense (migration 0154).
Page: /shop/vendor/expenses/ (sirf owner). Baqi: 3 profit report + CSV, 4 volume test.

Step 3 of 4: profit report + CSV - bana (user ne Step 2 accept kiya). Page: /shop/vendor/profit/. Migration nahi.
Baqi: Step 4 volume test (1,000).
Naye mile masle: (a) MAJOR, READ-ONLY: sale return par vendor ka hissa statement mein kam nahi hota.
(b) Tasheeh: /shop/vendor/pos/ external POS ka token page hai, counter sale nahi.
