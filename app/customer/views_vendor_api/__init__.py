"""
Vendor Android app ke liye JSON API (token login).

Phase V1: foundation - login / logout / me. Baqi saari vendor API isi file ke helpers par khadi hongi.
Phase V2: push-token (FCM token register/refresh) aur logout par token hatana.
Phase V4: dashboard (aaj/hafta/mahina sale, orders, earnings, stock, 7-din chart, warnings) + store Open/Closed switch.
Phase V5: orders tab - list (Naye / Chal rahe / Mukammal + search + page), action (accept/reject/ready/delivered), poll.
Phase V6: order detail (items + images, customer, payment, status steps, rider, commission), live track (rider ki location),
          assign-rider (list + assign).
Phase V8: products tab - list (search/filter/page), toggle (shop par show/hide), quick-update (rate/discount/naya stock).
Phase V9-A: product add/edit - form-data (category/brand/unit list + limits + edit ke liye maujooda values),
          add (POST products/), edit (POST products/<id>/), naya category/brand/unit (POST masters/<kind>/).
          Validation web wali `_clean_product_form` / `_validate_image` hi hai. Photo optional hai (V9-B: app camera/gallery se bhejti hai).
Phase V10: stock tools - stock list (kam / khatam), stock adjust (add / minus + wajah, bulk), per-product threshold, stock history.
          Stock add/minus ki logic `vendor_stock.py` (add: `_add_stock`, minus: FIFO); history `VendorStockLog` (migration 0062).
Phase V11: sales tab - sales (summary, COD/online, profit, chart, top/slow), statement (din wise), orders (drill-down),
          export (CSV / PDF). Numbers web ke `_analytics_data` se; profit ke liye Product.purchase_rate (migration 0063,
          khali ho to profit 'N/A'). Add/edit product ab optional `purchase_rate` bhi leta hai.
Phase V12: rider cash - list (pending + history + jod) aur confirm / reject. Logic `rider_cash_service` ki hai (web wali wahi),
          confirm par RiderSettlement(cash_in) banti hai; reject par raqam rider ke paas hi rehti hai. Koi migration nahi.
Phase V13-B: offers - product par waqt-wala discount (start-end date). List / create / edit / toggle / delete + product picker.
          Product ki price kabhi nahi badalti: customer ko dikhate waqt offer upar se lagta hai (`offers.py`), khatam hote hi
          price khud pehli jaisi. Nayi table `ProductOffer` (migration 0064, sirf additive).
Phase V13: coupons - list (+ summary), create, edit, toggle (chalu / band), delete. Validation web wali `_clean_vendor_coupon`
          hi hai (coupon engine `coupons.evaluate` checkout par wahi chalta hai). Istemal ho chuka coupon delete nahi hota,
          sirf band hota hai (hisaab ka record bacha rahe). Koi migration nahi. (Offers - V13-B - alag sub-step.)
Phase V14: reviews - list (rating ka khulasa, 5-1 star bars, filter: sab / jawab nahi diya / jawab diya, star, page) aur reply
          (jawab dein / badlein / hatayein). Logic web ki `views_extras.save_vendor_reply` hi hai; customer ka naam privacy ke liye
          'Hadi A.' jaisa. Naye review par push pehle se (V2 `notify_new_review`). Koi migration nahi.
Phase V15: store settings - GET/POST `store/` (section-wise save: basic / timing / delivery / branding) aur `store/location/`
          (blue-tick location verify). Validation web ki `vendor_store_settings` / `vendor_location_verify` wali hi hai
          (`_parse_time`, `_parse_money`, `_areas_from_post`, `_validate_image`, `parse_coords`). Koi migration nahi.
Phase V16: profile (GET/POST: owner naam, email, city, address + support / privacy links), password badalna (naya token milta hai,
          doosre phone khud logout, un ke push token bhi hat jate hain) aur account delete (web `delete_account_vendor` wali hi
          rules + wipe: `views_account_deletion.wipe_vendor_account`). Koi migration nahi.
Logic wahi hai jo views_vendor_portal.vendor_login ka hai (phone + password, lockout), bas JSON mein.
Token Django ke signing se banta hai (salt 'vendor-api-v1', 30 din; vendor ka password badalne par
purane token khud band ho jate hain).

Header:  Authorization: Bearer <token>
Error format hamesha:  {ok: false, error: '...', code: '...'}   (message == error, app ki asani ke liye)

Usool:
- Har API sirf us vendor ka data de (profile.vendor). Doosre vendor ka order/product kabhi nahi
  (`owned_order_or_404` jaise helpers neeche hain, aglay phases inhi ko use karein).
- Unapproved vendor sirf login + status (me) dekh sakta hai. Baqi sab API `@vendor_api([...])` se
  approved vendor ke liye hain (approval_required=True default).
"""

# Compatibility facade: every old name is still importable from the package root
# (urls, tests and other modules keep using `from ..customer import views_vendor_api`).
from .core import (  # noqa: F401
    PENDING_MSG, TOKEN_MAX_AGE, TOKEN_SALT, _data, _err, _make_token, _media_url, _no_store,
    _profile_from_request, _rate_hit, _secure, _vendor_json, owned_order_or_404, vendor_api,
)
from .books import (  # noqa: F401
    api_expense_cancel, api_expenses, api_profit, api_purchase_cancel, api_purchases,
    api_purchase_pay, api_purchase_pay_cancel, api_supplier_save,
    api_purchase_bill, api_purchase_bill_pdf, api_purchase_return,
    api_purchase_bill_photo,
)
from .auth import (  # noqa: F401
    MAX_PUSH_TOKENS, api_login, api_logout, api_me, api_push_token,
)
from .dashboard import (  # noqa: F401
    DASH_DAYS, DASH_LOW_ITEMS, _FALSE, _TRUE, _dash_warnings, _hhmm, _money, _span, _store_json,
    api_dashboard, api_store_open,
)
from .orders import (  # noqa: F401
    ORDERS_PAGE_SIZE, ORDER_ACTIONS, ORDER_ITEMS_PREVIEW, PREP_OPTIONS, _order_allowed_actions,
    _order_delivery, _order_json, _parse_page, _parse_prep, _qty, _tab_counts, _tab_of_status,
    api_order_action, api_orders, api_orders_poll,
)
from .order_detail import (  # noqa: F401
    STALE_AFTER_SEC, TRACK_STATUSES, _RANK, _can_assign, _commission_json, _delivery_of,
    _detail_json, _fresh_order, _iso, _not_found, _order_steps, _owned_order, _riders_json, _wa_url,
    api_assign_rider, api_order_detail, api_order_track,
)
from .products import (  # noqa: F401
    DESC_MAX, MAX_DISCOUNT, MAX_STOCK, NAME_MAX, NAME_MIN, PRODUCTS_PAGE_SIZE, PRODUCT_STATUSES,
    PRODUCT_STOCK_FILTERS, QUICK_UPDATE_MAX_ITEMS, _FORM_KEYS, _REQUEST_KEY_RE, _current_form_value,
    _form_post, _form_product_json, _fresh_product, _named, _parse_purchase_rate, _product_counts,
    _product_create, _product_json, _product_qs, _quick_items, _raw, _stock_now, _stock_state,
    _validation_err, api_create_master, api_product_edit, api_product_form_data, api_product_toggle,
    api_products, api_products_quick_update,
)
from .stock import (  # noqa: F401
    STOCK_ADJUST_MAX_ITEMS, STOCK_FILTERS, STOCK_HISTORY_PAGE_SIZE, STOCK_PAGE_SIZE,
    STOCK_THRESHOLD_MAX, _adjust_items, _reserved_map, _stock_product_json, _stock_reasons,
    _stock_summary, api_stock, api_stock_adjust, api_stock_history, api_stock_threshold,
)
from .sales import (  # noqa: F401
    SALES_DRILL_GROUPS, SALES_EXPORT_MAX_ROWS, SALES_MAX_DAYS, SALES_PERIODS, SALES_SLOW_ITEMS,
    _DATE_RE, _export_rows, _lifetime_json, _parse_date, _pay_group, _period_json, _profit_json,
    _q2, _sales_pdf, _sales_range, _share_json, _slow_products, api_sales, api_sales_export,
    api_sales_orders, api_sales_statement,
)
from .rider_cash import (  # noqa: F401
    CASH_ACTIONS, CASH_HISTORY_PAGE_SIZE, CASH_PENDING_MAX, _cash_json, _cash_qs, _cash_summary,
    api_rider_cash, api_rider_cash_action,
)
from .coupons import (  # noqa: F401
    COUPON_TRUE, _coupon_form, _coupon_json, _coupon_not_found, _coupon_share_text, _coupon_summary,
    _coupon_usage, _coupons_payload, _one_coupon_json, _owned_coupon, _ymd, api_coupon_delete,
    api_coupon_edit, api_coupon_toggle, api_coupons,
)
from .offers import (  # noqa: F401
    _clean_offer, _offer_ends_on, _offer_json, _offer_not_found, _offer_overlap, _offer_share_text,
    _offers_payload, _one_offer_json, _owned_offer, _parse_ymd, api_offer_delete, api_offer_edit,
    api_offer_products, api_offer_toggle, api_offers,
)
from .reviews import (  # noqa: F401
    REVIEWS_PAGE_SIZE, REVIEW_FILTERS, _rated_reviews, _review_json, _reviews_summary,
    api_review_reply, api_reviews,
)
from .store import (  # noqa: F401
    DELIVERY_MINUTES, PROFILE_NAME_MAX, PROFILE_NAME_MIN, STORE_DESC_MAX, STORE_MONEY_MAX,
    STORE_SECTIONS, STORE_STATUSES, _STORE_APPLY, _STORE_DONE, _apply_basic, _apply_branding,
    _apply_delivery, _apply_timing, _area_groups, _location_json, _store_form_error, _store_minutes,
    _store_money, _store_response, _store_settings_json, _store_text, api_store, api_store_location,
)
from .profile import (  # noqa: F401
    PASSWORD_MAX, PASSWORD_MIN, PROFILE_ADDRESS_MAX, PROFILE_ADDRESS_MIN, PROFILE_CITY_MAX,
    PROFILE_EMAIL_MAX, _open_orders_count, _owner_name, _profile_full_json, _profile_response,
    _support_json, api_account_delete, api_password, api_profile,
)
from .extras import (  # noqa: F401
    api_big_vehicle, api_dispute_detail, api_disputes, api_item_schedule, api_menu_quality,
    api_order_items, api_pause, api_product_options,
)
from .marketing import (  # noqa: F401
    api_deal_end, api_deals, api_payouts, api_performance, api_promote, api_statement_pdf, api_statements,
)
from .support import api_support, api_support_detail  # noqa: F401
from .documents import api_document_file, api_documents  # noqa: F401
from .staff import api_staff  # noqa: F401
from .customers import api_customer_create, api_customer_resend_link, api_customer_reset_password  # noqa: F401
from .branches import api_branches  # noqa: F401
from .returns import api_purchase_returns, api_sale_returns  # noqa: F401
from .counter import (  # noqa: F401
    api_counter_customer_pay, api_counter_customers, api_counter_products, api_counter_sale_cancel,
    api_counter_sales,
)
