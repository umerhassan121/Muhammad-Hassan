# Step 11 report (smoke test)

**Asli smoke test (runserver, migrate, login) is session mein NAHI chal saka.** Django, settings.py, manage.py maujood nahi aur network band hai (Step 10 jaisi hi wajah). Is liye maine (a) static jaanch ki jo yahan mumkin thi, (b) ek ready smoke test aur runner script di jo aap ke system par chalegi.

## Pehle zaroori: Step 4 abhi baqi hai
`makemigrations` (0141) abhi nahi bani. Iske baghair `migrate` ke baad B ke 22 naye models ke tables nahi bante aur DB wale tests/smoke fail honge. Order: Step 4 (apne system par `python manage.py makemigrations app`) -> phir `./smoke_step11.sh`.

## Static jaanch ka natija (sab app/ ki 841 .py files)
- Sab files compile hoti hain (syntax error 0).
- `app/models/__init__.py` ki saari listed files maujood hain; B ke 12 naye model modules registered hain.
- Import resolution (legacy aliases aur models package ko samajh kar): 30 masle mile, neeche tafseel.
- Templates: 821 files; `{% url %}` ke 94 names urls mein nahi, 5 include/extends missing (tafseel neeche).

### Maine THEEK kiya (merge ki ghalti thi)
1. `app/tests_suite/tests_vendor_dashboard_api.py`: `from app.tests_vendor_api` -> `from app.tests_suite.tests_vendor_api` (Step 10 mein reh gaya tha; us ke baghair 15 vendor test files import par fail hoti).

### Merge se jude masle (aap ka faisla chahiye)
2. **Coupon (pehle se pending):** `views_customer_checkout` aur `views_vendor_api` import par fail: `_throttled`, `MAX_VENDOR_COUPONS`, `_clean_vendor_coupon` A ke `views_coupons.py` mein nahi. Guard ki wajah se 48 API routes (vendor 44 mein se zyada + customer checkout 4) band rahenge, aur vendor app ka bara hissa 404 dega. Templates `vendors/coupons.html` ke `coupon_create/edit/toggle/delete/list` names bhi isi ki wajah se missing. **Meri raaye:** A ka coupon schema rakhein aur B ke teen helper functions `views_coupons.py` mein add karwayein. Aap "haan" kahein to agla step yehi hoga.
3. **store_* routes:** 36 url names (`store_issue_list`, `store_dashboard`, `store_transfer_*`, `store_count_*` ...) ke path() kisi project mein nahi (Step 8 ki purani baat). `templates/store_issue/*` render hote hi `NoReverseMatch`. Jab tak routes na milein in pages ko link na karein.
4. **ShopTrafficMiddleware** abhi settings.MIDDLEWARE mein nahi (settings.py chahiye). Iske baghair traffic analytics data nahi banega.

### A mein pehle se (merge se nahi aaye, maine chheda nahi)
5. `module_catalog` mein `STORE_TYPE_UNITS`, `STORE_TYPE_MODULES`, `get_store_module_choices` nahi: `models/inventory/store_issue.py` registered hi nahi, is liye runtime par asar nahi, lekin store_issue views/admin load honge to ImportError.
6. `views_loan`, `views_subscription`, `create_missions`, `create_gamification_data`: un ke models (Borrower, SubscriptionPlan, Mission, Badge ...) kahin define nahi. Un ke templates (`loan/*`, `subscription/*`) ke url names bhi missing. Purana/adhura code lagta hai.
7. `app/utils/email_helper.py` mein `send_chat_notification_email` nahi (woh `chat_email_helper.py` mein hai); `views_customer_portal.py:2853` aur `models/trade/customer_portal.py:278` (`..utils` galat level) try/except ke andar hain, email chupchaap fail hogi.
8. `ai_insights.py:41` `risk_calculator` module nahi; `whatsapp_utils.py:155` `from ..admin import generate_invoice_pdf` (asal `admin/helpers.py` mein).
9. Admin templates `admin/base_site.html`, `change_form.html` wagaira Django admin ke hain (theek). `includes/stats_card.html` missing (templates/components/stats_card.html mein 1 jagah).

## Jo is session mein jaanchna mumkin nahi tha
`check`, `makemigrations --check`, `migrate`, runserver, asli login/orders calls, `views_frontend` ke lazy re-exports (urls.py ke ~1000 routes ka view-attribute check static tareeqe se bharosemand nahi).

## Aap ko kya chalana hai
1. Step 4: `python manage.py makemigrations app` (0141) aur migration file mujhe bhej dein.
2. `./smoke_step11.sh` (root mein). Naya test: `app/tests_suite/tests_step11_smoke.py` (119 API routes ko bina login GET/POST: 500 ya exception nahi aani chahiye; teeno API login galat password par 4xx; login pages 200/302).
3. Output (khaaskar failures) mujhe bhej dein, main har ek ki wajah likh kar theek karunga.
