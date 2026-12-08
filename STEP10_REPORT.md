# Step 10 report (tests)

**Tests chale NAHI.** Is session mein Django aur settings.py nahi hain (aur network band), isliye baseline (A ke purane tests) aur naye tests ka natija aap ke system par aayega. Jo hua wo sirf placement + static check.

## Kya laaya (A ke tareeqe: `app/tests_suite/`)
- 37 nayi test files B se (+ `tests_vendor_dashboard_api.py` = B ka tests_vendor_dashboard, kyunke A mein is naam ki alag file thi) = customer (15), vendor (15), rider (3: cash, phase3, push), location, order_emails, push.
- `tests/test_media_on_cloudinary.py` (B only).
- Run: `python manage.py test app.tests_suite` ya ek file: `app.tests_suite.tests_customer_api`.

## Adapt kiya
- Sab `app.tests_X` imports/docstrings -> `app.tests_suite.tests_X` (35 files).
- `tests_vendor_reviews`: `reverse('vendor_review_reply')` -> A ka `vendor_reply_review` (dono 300 char limit).
- `tests_vendor_detail/orders/sales`: DashBase ab `tests_vendor_dashboard_api` se.

## Jaan boojh kar nahi laaya (A ki file rakhi)
Same naam, alag content: tests_license (B mein 1 extra test), tests_password_reset (4 extra), tests_purchase_flow, tests_sale_flow, tests/ ki 5 files. `tests_posting_core.py` A mein ledger/ mein hai. `tests_coupons.py` (B ke Coupon schema ke 16 tests) -> `tests_coupons_B.py.pending` (discover nahi hota) coupon faisle tak.

## Static check (sab pass)
- Sab .py compile; cross-test imports resolve; 43 patch targets resolve; test mein use hone wale URL names/paths merged urls mein maujood.

## Mutawaqqe failures (merge ki wajah se, A nahi toota)
1. Coupon: tests_customer_coupons, tests_vendor_coupons, tests_customer_checkout (coupon wale), tests_vendor_api (coupon class) - coupon model/engine faisle tak. urls_api.py ka guard bhi in modules ko skip kar dega.
2. Jin tests ko vendor API ya checkout chahiye (tests_vendor_*.py, tests_customer_orders ...) wo guard ki wajah se 404 de sakte hain jab tak coupon faisla na ho.
3. Models se related: VendorProfile ke A-Decimal aur B-Float lat/lng dono hain; migration (Step 4) ke baghair saare DB tests fail honge.

## Aap ko chalana hai (Step 4 ke baad)
1. `python manage.py test app.tests_suite tests` (A ka baseline pehle, naye files ke baghair: `git stash`/branch par) - pass/fail count likhein.
2. Phir sab; failure list mujhe bhejein, main har ek ki wajah (A toota ya adaptation baqi) likhunga.
