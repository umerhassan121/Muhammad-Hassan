# Step 5 report (backend port, B -> A)

Base: MH_merged_progress.zip (A + Step 1 + Step 3). Django / settings.py not available here,
so `manage.py check` was NOT run. Verified with py_compile + a static import resolver (all app.* imports
and imported names checked against A's layout, _legacy_aliases and model registry).

## Ported (53 files)
- app/customer/ (26 new, same path as B): views_customer_api/cart/checkout/orders/reviews/favorites/notifications/
  account/coupons/home/products/stores/tools/track, views_vendor_api, views_rider_api, views_account_deletion,
  views_extras, views_location, whatsapp_link, thumbs, geo, payment_options, rider_cash_service, vendor_stock, checkout_cart
- app/customer/ (13, moved from B root; relative imports made absolute): customer_push, rider_push, vendor_push,
  3x *_push_signals, shop_traffic, shop_traffic_views, traffic_reports, traffic_reco, category_ai, category_signals,
  order_status_emails
- app/config/: storage.py, cdn_proxy.py (cdn_proxy is not imported anywhere in B)
- management/commands (10), templatetags/whatsapp_tags.py, views_frontend/system/traffic_analytics.py
- app/_legacy_aliases.py: +15 aliases so `app.customer_push`, `app.shop_traffic` etc. still resolve (B code and tests use them)
- app/apps.py ready(): +5 signal imports (order_status_emails, rider/vendor/customer push signals, category_signals)

## Blocked: 6 files import helpers that A's versions of shared files do not have (Step 7 files)
| B file needs | A file (lines A vs B) | missing |
|---|---|---|
| views_customer_checkout | views_coupons (60 vs 257) | _throttled |
| views_vendor_api | views_coupons | MAX_VENDOR_COUPONS, _clean_vendor_coupon |
| views_customer_home | views_customer_portal (3141 vs 2956) | _home_tiles |
| views_customer_products | views_customer_portal | _alias_product_ids |
| views_customer_reviews | views_reviews (223 vs 137) | notify_review |
| views_rider_api | views_rider_portal (1179 vs 621) | TRACK_STATUSES, save_rider_location |
| views_vendor_api | views_vendor_portal (1340 vs 1145) | _apply_product_edit, create_master_entry |
| views_vendor_api | views_vendor_tools (454 vs 311) | LOW_STOCK_DEFAULT, OPEN_STATUSES, _analytics_data, _csv_safe, _stock_rows, quick_update_product |
Until these are added, importing those API views will raise ImportError (urls not wired yet, so nothing breaks today).

## Deliberately NOT copied
- report_exports.py: byte-identical to A's store/store_exports.py (already aliased)
- checks.py (MySQL-only check), module_roles.py: not in the Step 5 list; module_roles is used by B's context_processors/module_access/lite_edition (Step 7)
- models/trade/favorite_stores.py: A already has FavoriteStore in trade/favorites.py (duplicate class)
- middleware_old.py, pwa_views.py, "pwa_views (1).py": as guide says
- B-only root views_frontend/ai_ops.py + models/ai_ops.py, expenses_budget.py, shareholder_cash.py: unclear, not in guide
