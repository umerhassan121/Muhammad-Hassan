# Web parity - vendor app changes

## Step 6 (part 1) - Design (like the web vendor.css)
- lib/theme.dart: blue primary #2563eb, accent/ok/warn/bad/info colours, bg #f3f4f6, card radius 18, kCardShadow. The old kTeal / kTealDark are now aliases of the blue colour.
- dashboard.dart, orders.dart: removed Colors.teal. tool/patch_notification.py and pubspec.yaml: blue colour.
- Remaining: the 6 groups on the More screen, launcher icon (may still be teal).

## Step 7 (V-B) - Vendor Menu + Orders extras
Server (NO migration, reuses the same web logic): `app/customer/views_vendor_api/extras.py`, 8 new routes (`app/urls_api.py`):
`schedule/`, `menu-quality/`, `products/<id>/options/`, `disputes/`, `disputes/<id>/`, `orders/<id>/items/`, `orders/<id>/big-vehicle/`, `pause/`.
The order detail JSON now also has the item `id`, `can_change_items` and `big_vehicle` (status). Tests: `app/tests_suite/tests_vendor_extras_api.py`.

App (vendor_app/lib):
- widgets/load_view.dart - common loading / error + Try again / offline / pull-to-refresh.
- screens/item_schedule.dart (More > Menu > Item schedule), menu_quality.dart (More > Menu > Menu quality; "Fix" opens the product form),
  product_options.dart (Products > tap a card > "Options (Size, Extras...)"), disputes.dart (More > Orders > Disputes; Open/Closed, one reply + optional photo),
  order_items.dart (Order detail > Items > "Change / remove"), big_vehicle.dart (Order detail > "Big vehicle"), busy_mode.dart (More > Orders > Busy mode).
- The 3 "Coming soon" items on the More screen (Disputes, Item schedule, Menu quality) now open the real screens; hiding by flags/role works as before (`hidden` in `/api/vendor/me/`).
- Printer / POS receipt: not built yet (as decided earlier in the guide: share PDF or Bluetooth).

How to test: deploy the server -> `python manage.py test app.tests_suite.tests_vendor_extras_api` -> `flutter analyze` -> APK -> check on a phone.

## Step 8 (V-C) - Vendor Marketing + Money
Server (NO migration, reuses the same web logic): `app/customer/views_vendor_api/marketing.py`, 7 new routes (`app/urls_api.py`):
`deals/`, `deals/<id>/end/`, `promote/`, `performance/`, `payouts/`, `statements/`, `statements/pdf/`.
- Deals: the rules of `views_vendor_deals` (limit, flash %, combo price). Flag `vendor_deals_enabled`.
- Promote: `sponsored.py` (request, daily budget, report). Flag `shop_sponsored_enabled`.
- Performance: `perf_metrics` + `vendor_perf_rules` (score, accept rate, prep time, rating, advice).
- Payouts: `payout_requests.py` (withdrawable, save account [re-enter password], request, cancel). Flag `vendor_payout_request_enabled`.
  Money calculations happen on the server only. Requests / deals / promote carry a `request_key`: if the same key arrives twice, nothing is created the second time. The server's "only one pending request at a time" rule also applies.
- Statements: `vendor_statement.build_statement` (JSON) and `render_pdf` (PDF share).
- `vendor_nav.py`: the Payouts item has `flag: vendor_payout_request_enabled` (the web view already honoured the flag; now it is hidden in the menu too, via the app's `hidden`).
Tests: `app/tests_suite/tests_vendor_marketing_api.py`.

App: screens/deals.dart, promote.dart, performance.dart, payouts.dart, statements.dart; the Marketing + Money items on the More screen now open the real screens
(the Performance key is now `vendor_my_performance`, like the web url name). `utils.dart` has `newRequestKey()`.
Sales tab: already uses the web `_analytics_data` (V11); no new numbers were created in this step.
For the money features (Payouts / Statements), run at least 5 test orders yourself afterwards and compare the figures with the web.
