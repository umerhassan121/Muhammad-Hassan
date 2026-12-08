# Merge progress (A = MH base, B = Prfinal)
DB decision: abhi live nahi (testing) -> Option X: A ki history base, B ke models nayi migrations (0141+) mein.

## Done
- Step 12: safai (4 .bak hate, pycache saaf) + MERGE_REPORT.md. Merge code-level mukammal, magar chala nahi (Step 4, coupon faisla, settings.py baqi)
- Step 11 (sirf static, chala nahi): STEP11_REPORT.md, smoke_step11.sh, app/tests_suite/tests_step11_smoke.py; tests_vendor_dashboard_api import fix. Asli smoke Step 4 ke baad aap ke system par
- Step 10 (sirf placement, tests chale nahi): 37 nayi test files app/tests_suite/ mein -> STEP10_REPORT.md
- Step 9: 3 Flutter apps (210 files) copy; 119/119 endpoints urls mein maujood -> STEP9_REPORT.md. Vendor app ko coupon faisla chahiye (48 routes guard ke peeche)
- Step 8: 46 files (store_issue 26, legal 3, traffic_analytics, 5 vendor/customer partials, 11 icons, 3 CI scripts) -> STEP8_REPORT.md. Open: store_* URL routes kisi project mein nahi
- Step 6: urls (STEP6_REPORT.md): 24 web + 119 API routes (app/urls_api.py). 48 API routes coupon guard ke peeche
- Step 1: git base + branch merge-prfinal
- Step 3: B ke 22 models A mein + naye fields (details: purani MERGE_PROGRESS)
- Step 5: B ki 53 backend files (API views, push, shop traffic, commands) -> STEP5_REPORT.md
- Step 7 (221 files): merge_decisions.csv (226 rows) + STEP7_REPORT.md. Sirf coupons PENDING, urls.py Step 6 par

## Open (aap ke faisle chahiye)
1. Coupon model (PENDING, STEP7_REPORT.md mein meri raaye): A (trade/coupon.py) vs B (trade/coupons.py) schema alag. Jab tak faisla nahi, views_customer_checkout
   aur views_vendor_api import par ImportError denge (views_coupons / coupons.py mein B ke functions missing).
2. B product-offer discount web cart/price (get_product_final_price) mein abhi nahi lagti.
3. B ka 'nearest' store sort (geo.py) views_stores mein nahi.

## TODO
- python manage.py makemigrations app -> 0141 (Step 4) - Django aap ke system par chahiye
- Step 11 smoke, Step 12 safai
- VendorProfile: A ke Decimal lat/lng aur B ke Float latitude/longitude dono hain

4. ShopTrafficMiddleware settings.MIDDLEWARE mein add karna hai (settings.py chahiye)
5. product_delete (B) aur frame_embed prefixes chhode gaye
