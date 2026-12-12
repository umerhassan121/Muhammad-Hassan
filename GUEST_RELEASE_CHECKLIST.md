# Guest Checkout - Release Checklist (Step 9)

## 0. Is zip mein Step 9 ke kya badla
- `.github/workflows/deploy.yml`: GUEST_* aur WHATSAPP_GUEST_*_TEMPLATE ab repo **Variables** se server tak pahunchte hain (pehle nahi pahunchte the, to rollback switch kaam hi nahi karta).
- `P1/settings.py`: khali env par crash / galat default na ho (`_env_int`, `_env_bool_blank_default`). Warna Variable set na hone par GUEST_ORDER_ENABLED khud False ho jata.
- Koi naya migration nahi. Sirf purani `0152_saleorder_awaiting_call` (Step 6) chalegi.

## 1. Live se pehle: tests (apne PC par, main par push se PEHLE)
```
git checkout -b guest-release
pip install "django>=5.2,<5.3" mysqlclient django-import-export django-axes reportlab openpyxl pillow python-barcode qrcode cryptography python-dotenv requests django-pwa whitenoise django-cloudinary-storage firebase-admin
python manage.py makemigrations --check --dry-run      # kuch nahi aana chahiye
python manage.py test app.tests_suite.tests_guest_order app.tests_suite.tests_guest_account app.tests_suite.tests_guest_web app.tests_suite.tests_guest_whatsapp app.tests_suite.tests_guest_hold app.tests_suite.tests_guest_flow app.tests_suite.tests_guest_abuse -v 2
python manage.py test      # poora suite (purane checkout / cart / sale order / vendor / rider bhi)
cd customer_app && flutter pub get && flutter analyze && flutter test
```
Note: deploy.yml mein tests nahi chalte. Main par push = seedha live.

## 2. GitHub: Settings > Secrets and variables > Actions > Variables
Sab optional. Na lagayein to settings.py ke default chalte hain.
| Variable | Shuru ki value | Matlab |
|---|---|---|
| GUEST_ORDER_ENABLED | True | **Rollback: False** |
| GUEST_ORDER_IP_LIMIT / _PHONE_LIMIT | 10 / 5 | orders per ghanta |
| GUEST_ORDER_MAX_TOTAL | (apni hadd) | 0 = koi hadd nahi |
| GUEST_CONFIRM_ABOVE | (apni raqam) | is se bade order par call-hold (Step 6) |
| GUEST_OTP_MODE | first | first / always / off |
| GUEST_OTP_ABOVE, GUEST_OTP_IP_LIMIT, GUEST_OTP_TRUST_DAYS | 0, 10, 30 | |
| GUEST_SUSPECT_ORDERS, GUEST_ABUSE_DAYS | 3, 30 | abuse report |
| GUEST_OTP_SUSPECT_ALWAYS | False | shak wale phone par har baar OTP |
| WHATSAPP_GUEST_RECEIVED_TEMPLATE / _ONWAY_ / _DELIVERED_ | Meta template ke naam | khali = WhatsApp update band |
Secrets pehle se: WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_CLOUD_TOKEN. Variable: WHATSAPP_OTP_TEMPLATE, WHATSAPP_TEMPLATE_LANG.

## 3. Meta (aap ka kaam)
- Authentication template (OTP) approved.
- 3 Utility templates approved: order received, rider on the way, delivered. Variables: {{1}} order number, {{2}} tracking link.
- OTP ke baghair guest order chalta hai, magar OTP hifazat nahi deta. Production mein WhatsApp OTP lagayein.

## 4. Deploy
1. Tests pass -> branch `main` mein merge / push.
2. Actions run mein dekhein: "Apply Migrations" step mein `0152_saleorder_awaiting_call` apply ho (migration guard OK aana chahiye: sirf AddField + RunPython).
3. Site `https://kwl.uqn88.store` khule; `/api/customer/guest/track/xxx/` 404 JSON de (500 nahi).
4. Customer APK: main push par `build-flutter-apk` job khud banata hai (commit mein `[skip-apk]` na likhein). Artifacts > customer-apk-<run>. Asli phone par install.

### Install app link (khud ban jata hai)
- `build-flutter-apk` job ab customer APK ko GitHub Release `customer-latest` (file `shop.apk`) par rakhta hai, aur server job us link ko website ke "Install app" button / guest success card ko deta hai.
- **Pehli baar:** server job APK job se pehle shuru hota hai, is liye pehle deploy par button nahi dikhega. APK job khatam hone ke baad agla push ya auto-restart (~5 ghante) par aa jayega. Jaldi chahiye to Actions > Run workflow.
- **Zaroori:** repo public ho (Release ka link sab ko khulta hai). Private ho to ye link customers ko nahi khulega.
- Manual override: Variable `SHOP_APK_URL` (https). Server par `media/apk/shop.apk` rakhi ho to wahi pehle chalti hai.
- Keystore secret (KEYSTORE_BASE64) na ho to APK debug key se sign hoti hai. Customers ko dene se pehle signing lagayein, warna baad mein key badalne par update install nahi hoga.

## 5. Haath se test (apne test number par)
1. App: bina login cart -> "Bina login order karein" -> OTP aaye -> order ban jaye -> success screen.
2. Admin sale order list mein GUEST badge. Order detail mein Block / Call confirmed.
3. Tracking: app ke Orders tab mein order; link `/shop/track/g/<token>/` browser mein (phone/address nahi dikhna chahiye).
4. Vendor accept -> rider assign -> pickup -> delivered; teeno WhatsApp message aayen, dobara event par dobara nahi.
5. Bada order (GUEST_CONFIRM_ABOVE se upar): vendor app mein NAZAR NA aaye; admin "Call confirmed" ke baad aaye.
6. Website: bina login checkout -> order -> tracking link -> "Account bana lein".
7. Account bana lein (app + web): purane orders Orders tab mein aa jayein.
8. Same phone se registered / ERP customer ka order guest ban kar na jaye (phone_registered).
9. Admin > orders/guest-abuse/ report, Shak wala badge, Block.
10. Login wala purana customer: checkout, cart, tracking bilkul pehle jaisa.

## 6. Rollback
GitHub Variable `GUEST_ORDER_ENABLED=False` -> Actions > Run workflow (ya koi push). Guest order, OTP aur web guest form band; baqi sab chalta rahe. Migration 0152 wapas nahi karni (sirf do naye column, nuksan nahi).
Mukammal wapsi: pichla commit revert karke push.

## 7. Yaad rakhein
- Tracking link jis ke paas ho wo status dekh sakta hai (phone / address nahi). Public na karein.
- Guest ko push nahi aata: app mein polling + WhatsApp.
- Is sandbox mein Django / Flutter nahi tha, is liye in tests ki aakhri tasdiq aap ke PC par honi baqi hai.

## 8. Vendor "Mark as delivered" fix (rider assign ho to band)
- Rider assign hone par vendor app / web / POS se "delivered" nahi hota (server 409 deta hai, app mein button chhup jata hai). Delivered rider ke raaste se hi hoga.
- Rider assign na ho (vendor khud deliver kare ya pickup) to pehle jaisa chalta hai.
- Test: `python manage.py test app.tests_suite.tests_vendor_deliver_guard -v 2`
- Haath se: order ready karein, rider assign karein, vendor app mein "Mark as delivered" nazar nahi aana chahiye; rider app se deliver hone par order delivered ho.
