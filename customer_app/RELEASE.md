# Customer App - Release (Phase C17)

## 1. Audit (state before C17 -> what was done)

| Area | Found | What was done |
|---|---|---|
| Ownership | Every data endpoint filters by `profile.customer`; another customer's order/address returns 404 | Tests: every non-public endpoint returns 401 on a wrong token; another customer's order/track/chat/cancel returns JSON 404 |
| Token | 30-day expiry + invalidated on password change (already in place) | Tests for expired / tampered tokens |
| Rate limit | `CUSTOMER_API_RATE_LIMIT` existed in code but was not set in settings (i.e. **off**) | Set to 240 req / 60 sec in settings (per customer when logged in, per IP for guests; 429 + `Retry-After`). Login IP limit 60 / 5 min, register 20 / hour. Can be changed via `.env`, 0 = off, automatically off in tests |
| Error responses | If a view raised `Http404`, Django's HTML 404 page went to the app | Now every API returns JSON: 404 `not_found`, unexpected errors 500 `server_error` (traceback / details never go to the app, only to the server log) |
| Response size | gzip already on (customer API) | No change |
| Cache / headers | `no-store` + `nosniff` already set | Confirmed with a test |
| Images | Lists already use `thumb_url` (360 px) | No change |
| Logging | Passwords / tokens are not logged anywhere | A source-scan test (`LoggingTests`) keeps it that way |
| Crash safety (app) | Global handlers + `CrashView` in release already present | No change |
| Timeouts (app) | 25 sec + retry on GET already present | No change |
| Release | Debug-signed APK only | **Signed AAB + APK** via workflow `build_customer_release.yml` (from secrets) |
| Version | 1.0.0+1 | **1.0.0 (17)**; `check_app.py` checks that pubspec and `kAppVersion` match |

**Deliberately not done:** dark mode (optional in the plan), final name (you haven't given it yet, see below), Play Store listing / screenshots (your task), N+1 query profiling (Django could not run in this chat; check on the server with `silk` / the query log).

## 2. Final name

Currently the placeholder **Customer App**. The name changes only via `APP_NAME`: in the `env:` of `build_customer_apk.yml` and `build_customer_release.yml`, identical in both (`check_app.py` catches any difference).

## 3. Release signing (one-time setup)

1. Create a keystore on your own computer (**never put it in the repo / zip, keep a safe backup; if it is lost, Play Store updates stop**):
   ```
   keytool -genkeypair -v -keystore customer-upload.jks -alias customer -keyalg RSA -keysize 2048 -validity 10000
   ```
2. Create text with `base64 -w0 customer-upload.jks`.
3. In GitHub > Settings > Secrets and variables > Actions add:
   `CUSTOMER_KEYSTORE_BASE64`, `CUSTOMER_KEYSTORE_PASSWORD`, `CUSTOMER_KEY_ALIAS`, `CUSTOMER_KEY_PASSWORD`, `GOOGLE_SERVICES_JSON_CUSTOMER`.
4. Actions > **Build Customer Release (Play Store AAB)** > Run workflow. If a secret is missing, the workflow stops with a clear error (a release is never built with the debug key). Artifact: `customer-release` (AAB + APK).

## 4. Changing the version

Change `version:` in `pubspec.yaml` and `kAppVersion` in `lib/utils.dart` together (for the Play Store, `+N` must increase on every upload).

## 5. Play Store listing

- Privacy policy URL + account deletion link (the app has Account > Delete account; also provide a web link in Play Console).
- 512x512 icon, feature graphic, screenshots, Data safety form.
