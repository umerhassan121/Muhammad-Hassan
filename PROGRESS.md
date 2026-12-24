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

Step 4 of 4: volume test (1,000) aur poora suite - ho gaya. Profit feature ke 4 steps mukammal; user ki qubooliyat baqi.
Poora suite: 2,312 tests, 278 fail/error (pehle 2,289 mein 301). Naya koi fail nahi; 23 theek hue.
Khule: MAJOR 3 (login IP), 4 (offer price), 5 (Drive backup), 6 (fail tests), wapsi par vendor hissa; MINOR.

## FIX RETURN (MAJOR) - DONE (RAN), user ki qubooliyat baqi
Masla (test se sabit): sale wapsi / void bill par vendor ka hissa statement, balance, payout aur profit mein kam nahi hota tha.
Fix: app/customer/vendor_returns.py (ek hi hisaab). Wapsi us muddat mein katti hai jis tareekh ko hui.
Tests: 10 naye tests mein se pehle 7 fail + 1 test ki apni ghalti; ab tests_vendor_returns 13/13.
DHYAN: purani wapsiyan bhi ab ginti hain, is liye purane balance kam ho sakte hain; paise pehle de diye hon to balance minus.
Nahi badla: vendor app/web ka 'Analytics' andaza (order se banta hai, wapsi nahi ginta).
Migration nahi.

## VENDOR APP - Step 1/3 (server API) - DONE (RAN)
Naye: GET/POST /api/vendor/purchases/, POST .../<id>/cancel/, GET/POST /api/vendor/expenses/, POST .../<id>/cancel/,
GET /api/vendor/profit/?from=&to=. Sirf owner (staff ko 403). Koi migration nahi. tests_vendor_books_api 5/5.
Baqi: Step 2 app mein Profit + Purchase screens; Step 3 Kharch screen + statement mein wapsi ki line.
Dhyan: is environment mein Flutter SDK download band hai, is liye app code yahan build/run nahi ho sakta.

## VENDOR APP - Step 2/3 (Profit + Purchases screens) - likha gaya, APP NOT RUN
More > Money mein Purchases aur Profit (sirf owner; staff se server `hidden` se chhupte hain).
Dart sirf syntax check (parser); `flutter analyze` / build / phone test NAHI hua. Server tests 5/5 (RAN).
Pehle naya server lagayein, phir app. Baqi: Step 3 (Kharch screen, statement mein wapsi ki line).

## VENDOR APP - Step 3/3 (Expenses screen + statement returns line) - likha gaya, APP NOT RUN
More > Money mein Expenses; statement mein "Sale returns" line aur minus closing lal. Dart sirf syntax check.
`flutter analyze` / build / phone test NAHI hua. Pehle server, phir app.

## Purchases Step 5 (app se naya product) - likha gaya, APP NOT RUN
Purchases screen par "New product" button; mojooda product form, wapsi par list refresh. Server nahi badla.
Khula: form mein stock lazmi hai, wahi maal purchase mein likha to stock do dafa ginega (abhi sirf app mein warning).
Step 4 ka serial/naam search abhi baqi.

## Purchases Step 4 (barcode + serial search) - likha gaya, APP NOT RUN
Product list mein serial_no; app mein naam/serial search; scan barcode phir serial se milata hai; camera error par saaf message.
Camera permission vendor_app/tool/patch_manifest.py mein pehle se hai. Migration nahi.

## Purchases Step 7 (supplier ko wapsi) - server tests; APP NOT RUN
Nayi table VendorPurchaseReturn (migration lagayein). Stock, bill total, supplier baqi, profit average, bill/PDF update.
Rule: jis item ki wapsi hui wo cancel nahi hota. Wapsi ka undo nahi. Web page par sirf dikhti hai, wapsi app se.

## Vendor app New Sale: purchase jaisi multiple-item entry - likha gaya, APP NOT RUN
screens/new_sale.dart: Product | Qty | Price | + line, items list, total; price badla ja sakta hai. Server nahi badla.
- New Purchase / New Sale ka naya design (widgets/entry_ui.dart). Hisaab nahi badla. APP NOT RUN.

## Professional features (4 steps)
Step 1 likha gaya (APP NOT RUN): search product list, qty -/+, item edit + Undo, confirm summary. Server: purchase list mein stock.
Step 2 likha gaya (APP NOT RUN): receipt screen (WhatsApp, PDF, print), hold bill, % discount, udhaar baqaya. Naye packages pdf, printing.
Step 3 likha gaya (APP NOT RUN): supplier baqaya, pichla rate, munafa, bill photo. Migration 0162. Server tests 17/17.
Baqi: 4 draft save + jaanch.
Step 4 likha gaya (APP NOT RUN): draft save (sale + purchase). 4 of 4 likha; phone test baqi.
