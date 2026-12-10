# Web parity - vendor app badlav

## Step 6 (hissa 1) - Design (web vendor.css jaisa)
- lib/theme.dart: neela primary #2563eb, accent/ok/warn/bad/info rang, bg #f3f4f6, card radius 18, kCardShadow. Purane kTeal / kTealDark ab neele rang ke alias.
- dashboard.dart, orders.dart: Colors.teal hata diya. tool/patch_notification.py aur pubspec.yaml: neela rang.
- Baqi: More screen ke 6 groups, launcher icon (abhi teal ho sakta hai).

## Step 7 (V-B) - Vendor Menu + Orders ke extras
Server (migration NAHI, web ka wahi logic reuse): `app/customer/views_vendor_api/extras.py`, 8 nayi routes (`app/urls_api.py`):
`schedule/`, `menu-quality/`, `products/<id>/options/`, `disputes/`, `disputes/<id>/`, `orders/<id>/items/`, `orders/<id>/big-vehicle/`, `pause/`.
Order detail JSON mein ab items ki `id`, `can_change_items` aur `big_vehicle` (halat) bhi hai. Tests: `app/tests_suite/tests_vendor_extras_api.py`.

App (vendor_app/lib):
- widgets/load_view.dart - common loading / error + Dobara / offline / pull-to-refresh.
- screens/item_schedule.dart (More > Menu > Item schedule), menu_quality.dart (More > Menu > Menu quality; "Theek karein" product form kholta hai),
  product_options.dart (Products > card par tap > "Options (Size, Extras...)"), disputes.dart (More > Orders > Disputes; Open/Closed, jawab ek dafa + optional photo),
  order_items.dart (Order detail > Items > "Badlein / hatayein"), big_vehicle.dart (Order detail > "Bari gari"), busy_mode.dart (More > Orders > Busy mode).
- More screen ke "Jald aa raha hai" wale 3 items (Disputes, Item schedule, Menu quality) ab asli screens kholte hain; flags/role ka chhupana pehle jaisa (`/api/vendor/me/` ka `hidden`).
- Printer / POS receipt: abhi nahi banaya (guide ke mutabiq pehle faisla: share PDF ya Bluetooth).

Test kaise karein: server deploy -> `python manage.py test app.tests_suite.tests_vendor_extras_api` -> `flutter analyze` -> APK -> phone par check.

## Step 8 (V-C) - Vendor Marketing + Money
Server (migration NAHI, web ka wahi logic reuse): `app/customer/views_vendor_api/marketing.py`, 7 nayi routes (`app/urls_api.py`):
`deals/`, `deals/<id>/end/`, `promote/`, `performance/`, `payouts/`, `statements/`, `statements/pdf/`.
- Deals: `views_vendor_deals` ke qaide (limit, flash %, combo qeemat). Flag `vendor_deals_enabled`.
- Promote: `sponsored.py` (request, roz ka budget, report). Flag `shop_sponsored_enabled`.
- Performance: `perf_metrics` + `vendor_perf_rules` (score, accept rate, prep, rating, mashware).
- Payouts: `payout_requests.py` (withdrawable, account save [password dobara], request, cancel). Flag `vendor_payout_request_enabled`.
  Paise ka hisaab sirf server par. Request / deal / promote par `request_key`: wohi key do dafa aaye to doosri dafa kuch nahi banta. Server ka "ek waqt mein ek pending request" rule bhi hai.
- Statements: `vendor_statement.build_statement` (JSON) aur `render_pdf` (PDF share).
- `vendor_nav.py`: Payouts item par `flag: vendor_payout_request_enabled` (web view pehle se flag maanta tha; ab menu mein bhi chhupta hai, app ke `hidden` ke zariye).
Tests: `app/tests_suite/tests_vendor_marketing_api.py`.

App: screens/deals.dart, promote.dart, performance.dart, payouts.dart, statements.dart; More ke Marketing + Money items ab asli screens kholte hain
(Performance ka key ab `vendor_my_performance`, web ke url name jaisa). `utils.dart` mein `newRequestKey()`.
Sales tab: pehle se web ke `_analytics_data` se (V11); is step mein koi naya number nahi banaya.
Paison wale features (Payouts / Statements) ke baad khud kam az kam 5 test order chala kar hisaab web se milayein.
