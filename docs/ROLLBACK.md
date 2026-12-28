# Rollback

1. Pehle backup lein.
2. Purana folder delete na karein; wahi wapas jane ka raasta hai.
3. Is step mein code, database aur migrations nahi badle. Sirf nayi files judi hain:
   tools/make_release_zip.py, tests/test_release_zip.py, .dockerignore, .env.example,
   README.md, PROGRESS.md, MANIFEST.txt, docs/ROLLBACK.md, docs/DEPENDENCIES.md.
   Inhein hata dein to pehle jaisa ho jata hai.

## FIX 2 (ledger)
Pehle backup. app/ledger/posting.py purani ZIP wali file se badal dein. Koi migration nahi.
Jo khate aur entries ban chuki hon woh database mein rehti hain.

## FIX 1
Dono badli files pichli ZIP (step03) se wapas rakh dein. Data par koi asar nahi.

## FIX 2 (ticket)
Dono files pichli ZIP (step04) se wapas rakh dein.

## Profit Step 1
Pehle backup. `python manage.py migrate app 0152` (purchase record mit jayega), phir step05 wali ZIP ki files. Purchase se bara hua stock khud wapas nahi hota.

## Profit Step 2
Pehle backup. `python manage.py migrate app 0153` (kharch record mit jayega), phir step06 wali ZIP ki files.

## Profit Step 3
Sirf parhne wali report. step07 wali ZIP ki files wapas rakh dein; data par asar nahi.

## FIX RETURN
FIX RETURN wali badli files step09 ZIP se wapas rakh dein aur app/customer/vendor_returns.py hata dein. Koi migration nahi, database mein kuch nahi likha jata.

## VENDOR APP step 1
views_vendor_api/__init__.py aur app/urls_api.py step10 ZIP se wapas rakhein, books.py hata dein. Database nahi badla.

## VENDOR APP step 2
api.dart, more.dart, auth.py step11 ZIP se wapas rakhein; profit.dart aur purchases.dart hata dein.

## VENDOR APP step 3
api.dart, more.dart, statements.dart, auth.py step12 ZIP se wapas rakhein; expenses.dart hata dein.

## FIX BLOCKER (25 Dec 2026)
Pehle backup. Koi migration nahi, database mein kuch nahi badalta.
Pichli ZIP (project_full_updated_3) se ye files wapas rakhein: P1/settings.py, requirements.txt, Dockerfile, README.md,
app/customer/vendor_support.py, app/customer/views_vendor_tools.py.
app/middleware/office_access.py aur app/tests_suite/tests_blocker_fixes.py hata dein.
Wapas jane par daftar ka data dobara bahar walon ko dikhne lagega.

## FIX MAJOR (26 Dec 2026)
Migration nahi, database nahi badla. Wapas jane ke liye pichli ZIP (project_step10_v1) ki files wapas lagayein.
- Purani file app/templates/admin/Button.html ka naam ab button.html hai. Lagane se pehle purani Button.html delete karein
  (Windows purana naam rakh sakta hai).
- Account lock ab on hai. Agar masla ho to P1/settings.py se AccountLockoutMiddleware wali line hata dein.

## FIX MAJOR 2 (27 Dec 2026)
Migration nahi, database nahi badla. Wapas jane ke liye project_step11_v1 ki files lagayein.
Naye on hue hisse band karne ke liye P1/settings.py ki MIDDLEWARE list se un ki line hata dein.

## FIX MAJOR (27 Dec 2026)
Migration nahi, database nahi badla. Wapas jane ke liye project_step12_v1 ki files wapas lagayein.

## FIX PICKUP (27 Dec 2026)
Migration nahi. Wapas jane ke liye project_step13_v1 ki files wapas lagayein.

## FIX MINOR (28 Dec 2026)
Migration nahi, database nahi badla. Wapas jane ke liye project_step14_v1 ki files wapas lagayein.

Purani ZIP ke upar lagate waqt ye files server se delete karein (nayi ZIP mein nahi hain):
app/urls.py, app/customer/views_vendor_api.py (folder views_vendor_api/ rahe),
templates/components/sidebar.old.html, templates/components/sidebar (1).html,
templates/production/cosume_stock.html, inspect1.py, fix_cols.py, fix_date.py.
(fix_date.py asli sale ka data badal sakti thi.)
Admin support tickets ka naya address: /support-desk/tickets/
