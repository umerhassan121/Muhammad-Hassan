# Vendor App (Khanewal Connect - Android)

An app for store owners (vendors). Built on the structure of the Rider app; the backend is the JSON API `api/vendor/...`
(`app/customer/views_vendor_api.py`). Currently at **Phase V17 (polish, security, release)** - all 17 phases are now complete (details in `RELEASE.md`). Earlier phases up to **Phase V16 (profile, account & help)**: foundation (login, 5-tab shell, APK build) + **Dashboard tab** + **Orders tab** + **Order detail + live tracking** + **Push notifications (new-order alert even when the app is closed)** + **Products tab (list, search, filters, show/hide, quick update)** + **Product add / edit form (step-wise: Basic / Rate-Stock / Photo / Review)** + **product photo (camera / gallery, crop, compress, progress, retry)** + **Stock section (low / out-of-stock list, add / reduce stock, many products at once, low-stock threshold, history)** + **Sales tab (sales, cash vs online, profit, commission, statement, CSV / PDF share)** + **Rider cash (confirm / reject the rider's COD cash, history)** + **Coupons (create / edit / on-off / delete, preview, WhatsApp share)** + **Offers (discount on a product with start-end dates)** + **Reviews (view customer ratings and reply)** + **Store settings (basic, timing, delivery, areas, logo / banner, location verify)** + **Profile, password, account delete, help & alert settings**.
**V17:** rate limit + gzip + security headers on every API, small thumbnails in lists (thumb), global crash safety, offline bar, splash, haptics, signed **AAB** workflow (`build_vendor_release.yml`). How to release: `RELEASE.md`.

- App name (placeholder): **Vendor App** - change it from `env: APP_NAME` in `.github/workflows/build_vendor_apk.yml` and `build_vendor_release.yml` (both the icon name on the phone and the name inside the app come from here).
- Package name: `store.uqn88.vendor` (workflow `env: APP_ID`). Separate from the Rider app (`com.khanewal.riders88.app`).
- Fixed server: `https://kwl.uqn88.store` (workflow `env: API_BASE`) - not shown anywhere in the app.

## What works right now
- Login (phone + password, Bearer token, 30 days). Clear messages for wrong password / lockout / "Approval pending".
- If approval is pending, only the "Approval pending" screen is shown (Check again + Logout).
- 5 tabs: Dashboard, Orders, Products, Sales, More. More has the store card, logout, version.
- **Dashboard (V4):** greeting + store name + rating, **Open/Closed switch** (confirms before closing), alerts (new orders, stock,
  rider cash, product approvals, store closed / outside timing), today's sales + orders, week / month, order counts
  (New / In progress / Completed), earnings (sales, commission, your share), rating, products + low stock, 7-day chart, quick actions.
  Pull-to-refresh, skeleton while loading, error + retry. With no internet it shows the old data + an "Offline" message (data is saved on the phone).
  Badge for new orders on the Orders tab.
- **Orders (V5):** New / In progress / Completed tabs (with counts), search (order no / name / phone), order card (customer + call, items, COD/Online, total).
  **Accept** (prep time: 10/20/30/45 or custom), **Reject** (reason list), **Ready**, **Deliver** (confirm) - double-tap lock, a clear message if an action
  is taken on the same order from two places. While the app is open, new orders are polled every 25 sec (list refreshes by itself + soft sound/vibration). Pull-to-refresh, next page, skeleton, empty, error + retry.
- **Order detail + live tracking (V6):** tap an order card -> status stepper (New > Accepted > Ready > On the way > Delivered), **live map** (OpenStreetMap: store, customer, rider; rider location every 12 sec),
  rider card (call, **Assign / Change rider**), customer card (Call / WhatsApp / Map), items with photos, payment + commission estimate, history. The same Accept / Reject / Ready / Deliver buttons at the bottom.
  If there is no rider: "No rider assigned yet"; the map disappears by itself once the order is closed; a warning if the location is old.
- If the token is wrong / the password was changed, the app goes back to the login screen by itself.
- **Products tab (V8):** search (name / barcode), chips (All / Approved / Pending / Rejected / Low stock / Out of stock, each with a count),
  list or grid (remembered), a **shop show/hide switch** on every product (approved only; when off, customers do not see it),
  stock badge (out of stock = red, low = orange), **reason** on rejected products, "Approval pending" on pending ones. Tap a card = **quick edit**
  (rate, discount 0-90%, add new stock; same validation as the web quick-update, stock cannot go negative). Scroll down for
  the next page, pull-to-refresh, skeleton, empty, error + retry, old list + "offline" message when there is no internet.
- **Product add / edit (V9-A):** **New product** button on the Products tab (or "Add your first product" on an empty list); tap a card > quick edit > **Full edit**.
  3 steps: **Basic** (name, category search sheet, brand, unit, description) > **Rate / Stock** (rate, discount, stock + live estimates of "customer price" and "you receive") > **Review**.
  If the category / brand / unit is not found, type the name in the search box and tap **"+ Create new"** (if it is the same name, the existing one is picked). An unfinished form for a new product is kept as a **draft on the phone**
  (if the internet drops or the app is closed). Tapping Submit again / retrying does not create the product twice. In edit, stock is **added** (not reduced). Photo (**V9-B**): the form's **Photo** step - Camera / Gallery, crop, automatic compression before upload (long side ~1280 px, quality ~80, under 1 MB; server limit 5 MB), preview, remove / replace.
  A product has **only one main photo**. A **progress bar** on submit; if the internet drops, the form + compressed photo are kept and "Try again" resends the same product (request key).
  The draft also stores the photo path (cleared along with the temp photo after a successful submit). After submit the message comes from the **server** (live / admin approval / photo changed). Products without a photo get a **"Add photo"** mark on the card - tapping it opens the Photo step of the edit form directly.
  If changing the photo sends the product back to admin review (when auto-approve is off), the form warns about it beforehand. In edit, if you do not pick a photo, the old photo stays.
  The camera opens through the system camera app and, on Android 13+, the gallery through the system photo picker - so no separate CAMERA / gallery permission in the manifest.
- **Push notifications (V7):** after login the phone's FCM token is registered on the server (re-registered if the token changes, removed on logout). App closed / screen locked / background - in all three states you get alerts for new orders, cancellations, rider cash, reviews, stock.
  Two channels: **New orders** (separate "ding-dong" sound + long vibration) and **Other updates**. **Tap on a notification -> straight to that order** (a new-review alert opens the **Reviews screen**) (app closed, background or open - all three cases). When the app is open, an **in-app banner + sound** appears at the top
  (polling and push together ring only once). After login, a one-time **clear notification-permission screen** (Android 13+), **More > Alerts & permissions** for the permission, **Battery: Unrestricted** and the "Is this phone's alert linked to the server?" status + help for Xiaomi/Oppo/Vivo/Samsung.
  If one vendor is logged in on two phones, both get alerts. After logout that phone gets no alerts. Without the Firebase secret the app works as before (polling only).

- **Offers (V13-B):** More > **Offers**. Pick a product (approved + active only), discount % (chips: 5/10/15/20/25/30), start and end dates, and below it a
  **"How the customer will see it"** preview. On the card: on/off switch, tap = edit, WhatsApp share, delete. Chips: All / Active / Starting soon / Ended.
  An offer never changes the product's real price: the customer only sees the lower price + OFF badge during that period, and as soon as it ends the price returns to what it was.
  **Two discounts do not stack** - if the product has its own discount, whichever is bigger applies. Only one offer per product at a time (back-to-back is fine).
  Limits: from 1%, at most 90 days, and the upper limit of the discount depends on the commission (see below). An active offer's start cannot be changed; an ended offer cannot be reactivated.
  An item already in a cart keeps the price from when it was added (the same rule as the product discount).

## How to build the APK on GitHub
1. Push the whole project (`vendor_app` + `.github/workflows/build_vendor_apk.yml`) to a GitHub repo.
   **Do not push `license_private.key`** (it is in `.gitignore`).
2. **Firebase (for push, one time):** at https://console.firebase.google.com, in your project go to *Add app > Android*,
   package name **`store.uqn88.vendor`** (a SEPARATE app from the rider app). Download `google-services.json` >
   GitHub > Settings > Secrets > **`GOOGLE_SERVICES_JSON_VENDOR`** (paste the whole text).
   This secret is **required** for push (Phase V7). Without it the APK still builds, but push stays off.
   On the server it is the same `FCM_SERVICE_ACCOUNT_JSON` secret (the one used for rider push) - nothing separate.
3. GitHub > **Actions** > **Build Vendor APK** > **Run workflow**.
4. After 5-10 minutes, download **Artifacts > vendor-apk** under the run (the zip contains `Vendor-App.apk`).
5. Install it on the phone (you will need to allow Unknown sources).

## Folder
`lib/main.dart`, `theme.dart`, `utils.dart` | `lib/services` (api, app_state, push, prefs) | `lib/models` (vendor, profile, dashboard, orders, order_detail, products, stock, sales, rider_cash, coupons, offers, reviews, store_settings) |
`lib/screens` (login, shell, dashboard, orders, order_detail, products, product_form, stock, sales, rider_cash, coupons, offers, pending, more, profile, help, alert_settings, placeholder_tab, notification_permission, permissions_help) |
`lib/widgets` (empty_state, skeleton, notice_card, loading, section_title, stat_card, week_chart, sales_charts, status_stepper, live_map, in_app_banner) |
`tool/` (patch_gradle, patch_manifest, patch_push, patch_notification + `res/new_order.wav` - run by the workflow after `flutter create`) | `assets/icon/`.
Details: `docs/VENDOR_PHASE3.md` (foundation), `docs/VENDOR_PHASE4.md` (dashboard), `docs/VENDOR_PHASE5.md` (orders), `docs/VENDOR_PHASE6.md` (order detail + live tracking), `docs/VENDOR_PHASE7.md` (push notifications).

## Phase V10: Stock & inventory (Products tab -> the Stock icon at the top)
- Stock screen: chips **Low + Out / Low / Out / All** (with counts), search (name / barcode), **Add stock** and **Reduce** on every card,
  and in the three-dot menu **change the low-stock threshold** and **this product's history**. The history icon at the top = history for the whole store.
- **Add / reduce stock sheet:** quantity, reason (new stock / return / damaged / expired / lost ...), note, "Stock: 5 -> 35" preview. Negative stock, or stock
  held (reserved) for orders, cannot be reduced - the server gives a clear message. If the internet drops and you tap again, the stock is not added twice.
- **Bulk:** the "+" icon at the top lets you enter new stock for many products on one screen and add it all in one tap.
- Push: an alert as soon as stock gets low / runs out (once a day per product) + a daily **summary** push (on the server via cron: `python manage.py vendor_stock_summary`).
  Tapping the push = straight to the Stock screen.
- Barcode scan (optional) is not available yet: typing / speaking the barcode in the search box finds the product (no new native package was added).

## Phase V11: Sales, cash & profit (Sales tab)
- Period chips: Today / 7 days / 30 days / Pick dates. Summary: total sales, your earnings (after commission), orders, average order. Day-by-day line chart.
- **Cash (COD) vs Online** donut (tap = their orders). **Profit:** only on products where the *Purchase rate* is filled in (Product edit > Rate / Stock);
  if the purchase rate is empty it shows **N/A**. Detailed commission breakdown, top and slow-moving products, full all-time statement.
- **Statement:** day-wise earnings (delivered orders only). **Share:** CSV or PDF report via WhatsApp / email.
- The numbers match the web vendor portal's Analytics. Details + tests: `docs/VENDOR_PHASE11.md`.

## Phase V12: Rider cash (More > Cash from rider)
- The rider hands the COD cash to the vendor and sends a handover: the vendor gets a push (tap = straight to this screen). The pending card shows the amount, rider name / call, and which orders the cash is for.
- **Confirm** (after showing the amount again) = the rider's cash-in-hand goes down by that much; **Reject** (reason required) = balance stays the same, the rider gets the reason. The balance does not change without a confirm.
- History (confirmed / rejected) and the total received so far. Pending cash badge on the Dashboard. Details + tests: `docs/VENDOR_PHASE12.md`.

## Phase V13: Coupons (More > Promotion > Coupons)
- Your own store's coupons: percent / Rs off / free delivery, minimum order, total usage limit, per-customer limit, first order only, start / end dates. A **preview** ("How the customer will see it") while creating.
- On the card: usage bar, discount given so far, **on / off switch**, copy code, **WhatsApp share**. A coupon that has been used cannot be deleted (it is switched off) and its code / type / value cannot be changed.
- Validation and checkout are the same as the web (`_clean_vendor_coupon`, `coupons.evaluate`).
- On slow net / VPN, GET requests are retried once automatically. Details + tests: `docs/VENDOR_PHASE13.md`.

## Phase V13-B: Offers (More > Promotion > Offers)
- A time-limited discount on a product: pick a product, discount %, start / end dates. The customer sees the lower price + OFF badge only during that period; as soon as it ends the price returns to what it was. **The product's real price / discount is never changed in the DB.**
- Effect = max(the product's own discount, offer %) - they do not stack. One offer per product at a time. At most 90 days, 100 offers.
- **Commission limit:** the vendor's share is already fixed in the stock batch's 'cost' and an offer does not change it; so if the offer price goes below the vendor's share, the shop's commission would turn negative. By default the upper limit of the offer % is `100 x (1 - (1-d)(1-c))` (c = vendor's commission, d = the product's discount). To remove the limit, set `VENDOR_OFFER_CAP_TO_COMMISSION = False` in settings (then up to 70%).
- Backend: `app/customer/offers.py` (engine), `ProductOffer` table (migration **0064**, only a new table), `api/vendor/offers/...`. Customer side: `get_product_final_price`, store page, shop home, product detail. `Product.save()` never writes the offer to the DB.
- Tests: `python manage.py test app.tests_vendor_offers`.


## Phase V14: Reviews & ratings (More > Customers > Reviews)
- Top card: **average rating** + a 5-1 star bar (tap a bar = only reviews with that star; tap again = clear). Chips: **All / Not replied / Replied** (each with a count).
- Review card: the customer's name (for privacy shown as **"Hadi A."** - never phone / address), stars, order no, time, comment, **"View order"**.
- **Reply / edit / remove reply:** bottom sheet, up to 300 characters (with a counter), 2 "quick reply" templates (separate for 4-5 star and 1-3 star). The reply is shown to customers on the store page.
  Submitting it empty removes the reply. A long reply is not silently cut by the server; it gives a clear error.
- The push for a new review (V2) now opens the **Reviews screen** on tap (it used to open the order detail). Pull-to-refresh, next page (20 at a time), skeleton, empty, error + retry, old list + message when there is no internet.
- Backend: `GET /api/vendor/reviews/`, `POST /api/vendor/reviews/<id>/reply/` (`views_vendor_api.py`), the reply-saving logic is the web's `views_extras.save_vendor_reply`. No migration.
- Tests: `python manage.py test app.tests_vendor_reviews`. Details: `docs/VENDOR_PHASE14.md`.

## Phase V15: Store settings (More > Store > Store settings)
- **Hub screen:** a store card at the top (logo, banner, name, blue tick, currently open / closed and why), below it 5 sections - each section has its **own screen and its own Save** (a mistake in one does not block the others).
- **Basic:** store status (Open / Busy / Closed - confirms before closing), category, description (up to 1000 characters).
- **Timing:** an "Always open" switch or opening / closing time (time picker). Times that cross midnight (18:00 to 02:00) are fine. Outside the timing, customers see the store as closed (server `is_open_now`). The time is the **same for every day** (the model has no per-day times; no migration in this phase).
- **Delivery:** minimum order, delivery fee, delivery time (min - max, 5-600 minutes), areas - tick by city from the admin's list + enter your own areas that are not in the list (at most 50).
- **Branding:** logo and banner - camera / gallery, crop, compress before upload (5 MB limit), progress bar, "Remove" (with confirm).
- **Location verify:** a clear privacy notice + an agreement checkbox, then GPS location with a button (pin on the map + GPS error radius). If the error is more than 500 m, verify is blocked (try again inside the store / in an open area). On verify the store name gets a **blue tick**. Tapping the Dashboard's "location not verified" warning opens this screen directly.
- Backend: `GET/POST /api/vendor/store/` (POST has `section`: basic / timing / delivery / branding), `POST /api/vendor/store/location/` (`views_vendor_api.py`). Validation is the same as the web's `vendor_store_settings` / `vendor_location_verify` (`_parse_time`, `_parse_money`, `_areas_from_post`, `_validate_image`, `parse_coords`). No migration (last is 0064).
- New package: `geolocator` (the version used by the rider app) and in `tool/patch_manifest.py` only the foreground location permission (ACCESS_FINE / COARSE, not background).
- 2 items from the plan are not in this phase: **free-delivery limit** and **default prep time** - these fields do not exist in VendorProfile, and migrations were not allowed in this phase. If needed, do it in a separate small phase with an additive field.
- Tests: `python manage.py test app.tests_vendor_store`. Details: `docs/VENDOR_PHASE15.md`.

## Phase V16: Profile, account & help (More > Account)
- **Profile:** change owner name, email, city, address (only changed fields are sent to the server; on an error a clear list is shown and nothing is saved). **Store name, phone (login ID) and commission cannot be changed from here** (they are tied to accounting records) - contact support to change them. An email already used on another account is rejected. With no internet: the old copy + an "Offline" message.
- **Change password:** old + new (at least 6) + again. 5 wrong old passwords give a 10-minute lock (like the web login). On success this phone gets a new token, **tokens of other phones are closed automatically** (their next call takes them to the login screen) and the **push tokens of those phones are removed from the server too** (so a logged-out phone gets no alerts).
- **Delete account:** "Delete account" at the bottom of More. Password + tick + a final confirm dialog. Rules like the web: it is not allowed if there are running orders (pending / confirmed / processing / ready / partially delivered); 5 wrong passwords give a 10-minute lock (one counter shared with the web). Then the store is closed, products are hidden, name / email / address / logo are cleared, login is disabled, and push tokens are removed. The profile row is kept for accounting. If rider cash confirmation is pending, the app reminds you in advance (the web does not block it either).
- **Help & support:** the company's WhatsApp / call / email (from the server), "Not getting alerts?" help, the Privacy policy and the public Account delete web page (needed for the Play Store), app version.
- **Alert settings:** banner / sound / vibration for new orders and banner for other alerts - **only on this phone and only while the app is open**. When the app is closed, the sound / on-off is controlled from Android's notification settings ("New orders" / "Other updates"); there is a button on the screen to go straight there.
- Backend: `GET/POST /api/vendor/profile/`, `POST /api/vendor/password/`, `POST /api/vendor/account/delete/` (`views_vendor_api.py`). The web delete now uses the shared `views_account_deletion.wipe_vendor_account` (same web behaviour, plus push tokens are also cleared). No migration (last is 0064).
- Tests: `python manage.py test app.tests_vendor_profile`. Details: `docs/VENDOR_PHASE16.md`.
