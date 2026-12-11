# Vendor App - Release (Phase V17)

## 1. Audit (state before V17 -> what was done)

| Area | Found | What was done |
|---|---|---|
| Ownership | All 43 `@vendor_api` endpoints filter by `profile.vendor`; apart from login, no endpoint works without a token | New test: every `vendor_api_*` URL returns 401 without a token (`tests_vendor_release.TokenAuditTests`) |
| Token | 30-day expiry + invalidated on password change (already in place) | Tests for expired / tampered tokens |
| Rate limit | Only a phone+IP lockout on login | **On every API**: 240 requests / 60 sec per vendor (429 + `Retry-After`), IP limit of 60 / 5 min on login. Settings: `VENDOR_API_RATE_LIMIT`, `VENDOR_API_RATE_WINDOW`, `VENDOR_LOGIN_IP_LIMIT` (0 = off; automatically off in tests) |
| Response size | No compression | **gzip** (on the vendor API only, not the whole site) |
| Cache / headers | - | `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` on API responses (including the login response that carries the token) |
| Images | Full-size photos in lists | **Thumbnail** (360 px JPEG, `media/thumbs/`) - new `thumb` key in the products / offers lists; the old `image` key is unchanged. On cloud storage or any problem, the link to the original photo is used (no crash) |
| DB queries | Lists (orders, reviews, rider cash, products) already use `select_related` / `prefetch_related` | No N+1 found; no change |
| Logging | Passwords / tokens are not logged anywhere | A source-scan test keeps it that way (`LoggingTests`) |
| Crash safety | try/catch only inside screens | Global handlers (`FlutterError`, `PlatformDispatcher`, zone) + a clear "This section could not be opened" widget in release builds |
| Offline | Old data + message on every screen | **"No internet"** bar on the shell (+ Try again) - disappears by itself after a successful request |
| Timeouts | 20 sec (one retry on GET), upload 120 sec | Already fine; no change |
| UI states | Skeleton / empty / error + retry on every data screen | No blank screen found in the audit |
| Polish | - | Page transition, light haptic on tab change, splash screen (teal + icon), version 1.0.0 (19) |
| Release | Debug-signed APK only | **Signed AAB + APK** workflow (`build_vendor_release.yml`), using secrets |

**Deliberately not done:** dark mode (it was optional in the plan), the final app name (you have not told me yet - see below), Play Store listing / screenshots (your job).

## 2. Final name

The app name is currently the placeholder **Vendor App**. The name changes **only through `APP_NAME`**: in the `env:` of both workflows
(`build_vendor_apk.yml` and `build_vendor_release.yml`), one single word (it sets both the icon name on the phone and the name inside the app).

## 3. Release signing (one-time setup)

1. Create a keystore on your computer (**never put this file in the repo / zip, and keep a safe backup somewhere - if it is lost, Play Store updates stop**):
   ```
   keytool -genkeypair -v -keystore vendor-upload.jks -alias vendor -keyalg RSA -keysize 2048 -validity 10000
   ```
2. Create the base64 text: `base64 -w0 vendor-upload.jks` (Windows: `certutil -encode vendor-upload.jks out.txt`, or the same command in Git Bash).
3. GitHub > repo > Settings > Secrets and variables > Actions > New repository secret:
   - `VENDOR_KEYSTORE_BASE64` = the base64 text from above
   - `VENDOR_KEYSTORE_PASSWORD`, `VENDOR_KEY_ALIAS` (e.g. `vendor`), `VENDOR_KEY_PASSWORD`
   - `GOOGLE_SERVICES_JSON_VENDOR` (should already exist)
4. Actions > **Build Vendor Release (Play Store AAB)** > Run workflow. If a secret is missing, the workflow stops with a clear error (a release is never built with the debug key).
5. Artifact `vendor-release`: `Vendor-App-release.aab` (for the Play Store) and `Vendor-App-release.apk` (to install and try on a phone).

To change the version: the `version:` in `vendor_app/pubspec.yaml` (name+build number; the build number **must be increased** on every Play Store upload) and `kAppVersion` in `lib/utils.dart`, together.

## 4. After the backend

- No migration (last one is 0064). The new settings are optional (see the table above).
- Tests: `python manage.py test app.tests_vendor_release` (and the older `app.tests_vendor_*`).
- The `media/thumbs/` folder is created automatically on the server (the media folder must be writable). On cloud storage no thumbnails are created; the original photo is used.

## 5. Play Store checklist

- [ ] Public link to the privacy policy (the app already links it in Help / Profile; also add it in Play Console)
- [ ] Account deletion link (inside the app + web: `shop/vendor/account/delete/`) - mention it in the Play Console "Data safety" section
- [ ] Data safety form: phone number, name, address, store location (when verifying), photos, FCM token
- [ ] Explain the reason for the notification permission (Android 13+) and location (foreground only, store verification)
- [ ] Screenshots (phone), 512x512 icon (`assets/icon/app_icon.png`), feature graphic
- [ ] Upload the signed AAB, first to the "Internal testing" track

## 6. Final QA (last checklist from the PDF) - on your phone

Login / lockout / unapproved | token expiry | other phone logs out after a password change | new order alert (app closed + lock screen) |
Accept / Reject / Ready / Delivered | live map | no other vendor's data | product add (photo) / edit / on-off / quick update |
error on a large image | sales match the web | profit N/A | rider cash confirm / reject | exports open | coupon works at checkout |
review reply | store settings show up for customers | works on slow net | old data + bar when offline | layout on small / large phones |
signed release installs, version 1.0.0 (19) | privacy + account delete links.
