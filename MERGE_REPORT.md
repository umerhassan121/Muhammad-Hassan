# MERGE_REPORT: MH (A, base) + Prfinal (B)

Tareekh: 8 Dec 2026. **Halat: merge code-level par mukammal, lekin ABHI CHALA NAHI.** Poore merge ke dauran is session mein Django, settings.py, manage.py aur network nahi the. Is liye `manage.py check`, `migrate` aur tests kabhi nahi chale. Jo hua wo placement + static jaanch (compile, import resolver, URL/template names) hai.

## 1. Kya merge hua
| Step | Nateeja | Detail |
|---|---|---|
| 1 | git base + branch merge-prfinal | (aap ke system par git ke liye) |
| 3 | B ke 22 models + naye fields A mein | models/trade/* (rider_location, rider_cash, push x3, customer_cart, notification, order_key, vendor_stock, vendor_offer, shop_wishlist, shop_traffic), `app/models/__init__.py` mein registered. A ke fields nahi hate |
| 5 | B ki 53 backend files | API views (customer/vendor/rider), push + signals, shop traffic, 10 management commands, whatsapp_tags, storage/cdn_proxy; +15 legacy aliases; apps.py mein 5 signal imports. Detail: STEP5_REPORT.md |
| 6 | URLs | `app/urls_api.py` (119 API routes) + 23 web routes. A ke koi route nahi badle. URL name clash 0. STEP6_REPORT.md |
| 7 | 221 alag files ka faisla | merge_decisions.csv (A rakhi ~193, mix 28, B li 8, pending/chhoda baqi). STEP7_REPORT.md |
| 8 | templates/static/scripts | store_issue (26), legal (3), traffic_analytics, 5 partials, 11 icons, 3 CI scripts. serviceworker A ka. STEP8_REPORT.md |
| 9 | Flutter apps | customer_app, vendor_app, rider_app (210 files); 119/119 endpoints urls mein maujood. STEP9_REPORT.md |
| 10 | Tests | B ke 37 test files `app/tests_suite/` mein (imports adapt). STEP10_REPORT.md |
| 11 | Static smoke + naya smoke test | `app/tests_suite/tests_step11_smoke.py`, `smoke_step11.sh`. STEP11_REPORT.md |
| 12 | Safai | 4 .bak files hata di (sidebar.html.bak, index.html.bak_dash, index.html.bak_dash2, income_sources/dashboard.html.bak), sab __pycache__/.pyc saaf. Koi `_backups`, `.bad`, `pwa_views (1).py` nahi mila. Sab 841+ .py compile hoti hain |

## 2. Kya chhoda (jaan boojh kar)
- B ki migration files (numbers/history takrate hain). Naye models ke liye 0141 banni hai.
- `middleware_old.py`, `pwa_views.py`, `pwa_views (1).py`, `report_exports.py` (A ke `store/store_exports.py` ke barabar), `checks.py`, `module_roles.py`.
- B ka `models/trade/favorite_stores.py` (A ka FavoriteStore pehle se hai), `product_delete`, `frame_embed` prefixes, A ke barabar maujood web routes (wishlist, reset password, vendor_reviews ...).
- B ke `ai_ops`, `expenses_budget`, `shareholder_cash` (guide mein nahi, wazeh nahi).
- Coupon web routes x4 aur `tests_coupons_B.py.pending` (coupon faisle tak).
- A ka serviceworker.js (27 KB) rakha.

## 3. Kya baqi hai (is tarteeb se)
1. **Step 4 (aap ka system):** `python manage.py makemigrations app` -> 0141. Migration parh kar delete/rename/alter ka surprise dekhein. VendorProfile par A ke Decimal lat/lng aur B ke Float latitude/longitude dono hain: saaf karna hai.
2. **Coupon faisla (aap ka):** A (`trade/coupon.py`) vs B (`trade/coupons.py`) schema alag. Jab tak faisla nahi, 48 API routes (vendor app ke 44 + customer checkout ke 4) `urls_api.py` guard ke peeche band hain, aur A ke `customer/coupons.py` mein `evaluate`, `normalize_code`, `available_for_customer`, `apply_to_new_order` bhi nahi. Meri raaye: A ka schema rakhein, B ke helpers add karein. Faisle ke baad guard hatayein aur `.pending` test wapas lain.
3. **settings.py (aap se):** `app.middleware.middleware.ShopTrafficMiddleware` MIDDLEWARE mein; Firebase push credentials; INSTALLED_APPS/context processors ki jaanch. Saath hi `manage.py`, `requirements.txt`, `.github/workflows/*`, `google-services.json`.
4. **store_* routes:** 36 url names ke `path()` kisi project mein nahi, `templates/store_issue` tab tak NoReverseMatch dega.
5. `./smoke_step11.sh`, phir `python manage.py test tests` (A ka baseline) aur `python manage.py test app.tests_suite`. Failures bhej dein, har ek ki wajah likhi jayegi.
6. Chhote: product-offer discount web cart mein nahi lagta (`get_product_final_price`); B ka "nearest" store sort `views_stores` mein nahi; Firebase/android/ios folders CI banata hai.
7. A mein pehle se (merge ne nahi chheda): loan/subscription/gamification ke models gayab, `module_catalog` mein STORE_TYPE_* nahi, `email_helper` mein `send_chat_notification_email` nahi, `risk_calculator` nahi.

## 4. Faisle jo aap ki manzoori se huay
- Live DB: abhi live nahi (testing) -> Option X (A ki history base, B ke models 0141 se).
- A base, B ke sirf zaroori hisse (default A rakhna).
- Baqi faisle (coupon, store routes) abhi aap ki taraf se baqi hain.

## 5. Staging se pehle
Live server par daalne se pehle: backup, DB ki copy par migrate, staging par smoke + tests. Is merge ko abhi live par na daalein.

## 6. Deploy fix (GitHub par CSS nahi aa rahi thi)
Wajah: DEBUG=False par /static/ sirf STATIC_ROOT se serve hota tha aur collectstatic nahi chala tha. Fix: `urls.py` (zip ke root mein) mein `serve_static_any` (STATIC_ROOT, phir static/ folder). Is file ko config package ki urls.py ki jagah rakhein. `requirements.txt` mein `whitenoise` aur deploy.yml mein `collectstatic --noinput` bhi add karein.

## 7. Startup fix (ImportError _throttled)
`views_customer_account` -> `views_customer_checkout` -> `from .views_coupons import _throttled` site start hi nahi hone deta tha. `app/customer/views_coupons.py` mein `_throttled` (cache based, 10 koshishein/10 min, test_throttle ke mutabiq) add kiya. NOTE: B ka asal coupon code is zip mein nahi hai, isliye yeh andaza hai. Coupon API (apply/checkout/vendor coupons) poori tarah tab chalegi jab B ka `coupons.py` / Coupon model schema (evaluate, normalize_code, available_for_customer, apply_to_new_order, TYPE_FREE_DELIVERY, MAX_VENDOR_COUPONS, _clean_vendor_coupon) A mein aayega. Prfinal.zip chahiye.

## 8. System check error (fields.E304/E305): ShopWishlist vs WishlistItem
B ka `ShopWishlist` aur A ka `WishlistItem` ek hi kaam (customer ki wishlist) ke do models the aur dono ka related_name (`wishlist_items`, `wishlisted_by`) takraya. Faisla: A ka `WishlistItem` (alerts wala, superset) rakha; B ka `ShopWishlist` hata diya (model file, admin, `models/__init__`). B ke API/tools views aur tests ab `WishlistItem` use karte hain, is se web aur app ki wishlist ek hi table mein rahegi. Migration 0141 mein ShopWishlist ab nahi banega (21 ki jagah 20 CreateModel).
