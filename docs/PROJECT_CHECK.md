# Project check (2026-12-22). Sirf jaanch; app code nahi badla.

## Simple summary
Roz ke list pages aur hisaab 1,000 entries par theek. Magar 2 bare masle hain aur tests poore pass nahi.

## Masle
| # | Level | Masla | Mark |
|---|---|---|---|
| 1 | BLOCKER | store_orders._notify 'email' nahi leta, magar 3 jagah se bheja jata hai | RAN |
| 2 | BLOCKER | vendor_support.py mein open_count() maujood nahi: ticket banana / dobara kholna crash | RAN |
| 3 | MAJOR | Login record mein IP khali ho to login ka transaction toot jata hai (signals_security / track_login_attempt) | RAN (tests) |
| 4 | MAJOR | Web store page vendor offer price nahi dikhata (views_stores.store_detail); cart/checkout NOT VERIFIED | RAN (test) |
| 5 | MAJOR | Google Drive upload fail (purani log) | READ-ONLY |
| 6 | MAJOR | Bohat se tests fail, sab ki wajah abhi nahi dekhi | RAN |
| 7 | MINOR | Istemaal na hone wala code: app/views.py backup view (shell=True), views_loan.loan_make_payment (now missing), views_customer_portal.py duplicate | READ-ONLY |
| 8 | MINOR | config/context_processors.get_eligible_shareholders_count mein Decimal import nahi; istemaal NOT VERIFIED | READ-ONLY |
| 9 | MINOR | /accounts/ledger/ ek page mein 4.5 MB (data barhne par dheema) | RAN |
| 10 | MINOR | Asli folder mein logs / .bak | READ-ONLY |

## Tests
- Django discovery (manage.py test): 2,289 chale; 301 fail/error (92 fail, 209 error).
  Login IP wali line sirf phenkne wali copy mein band karke fail modules dobara: 212 fail/error.
  Un mein: _notify 22, open_count 6, axes ke saath client.login wali test tayyari taqreeban 50, baqi mukhtalif / nahi dekhe.
- tests/ folder (Django khud nahi uthata): function tests 539 pass, 31 fail; 20 script files pass;
  *_django files + backoffice: 79 chale, 51 fail/error (44 login wali wajah);
  14 aur files: 40 pass, 113 fail, 3 load nahi hui (hataye gaye Stores module ki purani tests). 113 ki wajah nahi dekhi.
- Internet band tha (nominatim, remove.bg): un par munhasir tests par asar ho sakta hai.

## Security (RAN)
pip-audit: koi maloom kamzori nahi. check --deploy: sirf 2 HSTS warnings. bandit high: check kiye gaye
tarfile aur backup shell wale nuqte khatra nahi (live backup page sirf superuser). Professional review phir bhi zaroori.

## Nahi chalaya
Flutter apps, exe, Docker build, load test, asli server. .github ZIP mein nahi tha.

## Update (profit feature ke baad)
Masle 1 aur 2 theek. Naya MAJOR (READ-ONLY): sale return par vendor ka hissa statement mein kam nahi hota.
MINOR: vendor dashboard 1,000 products par 1.6 MB. Suite: 2,312 tests, 278 fail/error, naya koi nahi.
