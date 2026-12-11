# Customer App (Khanewal Connect - Android)

An app for customers. It follows the same structure as the vendor app (`vendor_app/`) and the rider app; backend JSON API at `api/customer/...`
(`app/customer/views_customer_api.py`). Being built phase by phase (plan: `docs/Customer_App_Master_Plan.pdf`).

**Current: Phase C16 (Notification inbox, support, settings)** - A bell on every tab's app bar (with a badge for new items) opens the Notifications inbox
(history of every push; tapping opens the order / offers; "mark all as read"). In Settings you can switch Order updates / Offers alerts on or off (if Order updates is off,
pushes are not sent but the entry still appears in the inbox). Help has WhatsApp / call / email and FAQ (guests too; Order Detail sends a WhatsApp message about that order).
Migration **0069** (2 new tables). Backend: `app/customer/views_customer_notifications.py` - `docs/CUSTOMER_PHASE16.md`.

**C15 (Profile, addresses, account)** - Edit profile (name, email, gender, date of birth), My addresses (add / edit / delete / default, shown instantly at checkout),
Change password (logs out other phones, this phone stays logged in) and Delete account (same as web; blocked while an order is in progress). No migration. Backend:
`app/customer/views_customer_account.py` - `docs/CUSTOMER_PHASE15.md`.

**C14 (Reviews + ratings)** - On a delivered order, rate the store and the rider with stars + tags + a comment (once), view your own rating and the vendor's reply again,
and from the Store page open "See all reviews" (average, bars, reviews). No migration (existing OrderReview). Backend: `app/customer/views_customer_reviews.py` -
`docs/CUSTOMER_PHASE14.md`.

**C13 (Coupons + offers)** - Account > My coupons (Available / Used / Expired tabs, terms, expiry, copy code) and Account > Offers
(active offers, store-wise filter, "X% off" badge, countdown). At checkout, "View my coupons" lets you pick a coupon directly - each coupon shows
whether it applies to this cart (and why not, if it doesn't). "See all" on Home coupons / offers. No migration (existing Coupon / ProductOffer).
Backend: `app/customer/views_customer_coupons.py` - `docs/CUSTOMER_PHASE13.md`.

**C12 (Wishlist + favourite stores)** - A heart on every product and store: add to / remove from favourites (updates instantly, "Undo" available, guests get a
login prompt). Account > Wishlist (Products / Stores tabs, add straight to cart, out-of-stock / closed-store badge) and a "Favourite stores" strip on Home.
Synced with the web wishlist / favourite stores (same tables, no migration). Backend: `app/customer/views_customer_favorites.py` - `docs/CUSTOMER_PHASE12.md`.

**C11 (Push notifications, app side)** - As soon as an order's status changes (accepted, being prepared, rider assigned, on the way, delivered, cancelled)
an alert arrives on the phone, even when the app is closed or the screen is locked; tapping it opens that exact Order Detail (app closed / in background / open,
all three cases). Two channels: **Order updates** (high) and **Offers** (separate, can be turned off from the phone's settings). The token is sent to the server on login,
re-sent on refresh, and removed on logout / session end. When the app is open, an in-app banner appears at the top and Orders / Order Detail refresh silently. A clear
permission screen for Android 13+ (once, after login) and Account > Notification help (battery help, status, offers). No new backend work (server part of C2).
Files: `lib/services/push.dart`, `lib/widgets/in_app_banner.dart`, `lib/screens/notification_permission.dart`, `lib/screens/permissions_help.dart`.
Earlier: C7 (Cart) - the "+" buttons on Product / store / search now add to the real cart. Cart tab: item card (qty stepper, swipe to
remove + "Undo"), subtotal, delivery fee, minimum order warning, free-delivery bar (where the web offers it), "price changed" and "out of
stock / store closed" alerts, badge on the tab. A guest's cart is kept on the phone and merged into the server cart on login. One store at a time.
"Checkout" was still waiting for C8.
Backend: `app/customer/views_customer_cart.py` (+ new table `CustomerCart`, migration 0066) - `docs/CUSTOMER_PHASE7.md`.
Earlier: C3 (Flutter foundation + APK build) - `docs/CUSTOMER_PHASE3.md`; C4 (Area + Home) - `docs/CUSTOMER_PHASE4.md`;
C5 (Stores) - `docs/CUSTOMER_PHASE5.md`; C6 (Products: search, detail) - `docs/CUSTOMER_PHASE6.md`.

- App name (placeholder): **Customer App** - from `env: APP_NAME` in `.github/workflows/build_customer_apk.yml`.
- Package: `store.uqn88.customer` (`env: APP_ID`). Server: `env: API_BASE` (not shown anywhere in the app).
- Build: GitHub > Actions > **Build Customer APK** > artifact `customer-apk`. For push, the secret is `GOOGLE_SERVICES_JSON_CUSTOMER`.
- Static check: `python3 tool/check_app.py`.
