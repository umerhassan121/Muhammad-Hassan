# Step 7 report (221 alag files: A vs B)

Base: MH_merged_updated.zip. Django / settings.py yahan nahi, isliye `manage.py check` / tests NAHI chale.
Jo check hua: sab .py compile (0 syntax error), static import resolver (A ke muqable koi naya gap nahi,
sirf coupons), static signature checker (B-ported code ki calls vs A ke function signatures), template tag balance.

## Nateeja (merge_decisions.csv: 226 rows)
| Faisla | Files |
|---|---|
| A rakhi | 192 |
| mix (A + B ke hisse) | 27 (15 pehle ki + 12 is step ki) |
| B li (naya partial) | 4 |
| PENDING (aap ka faisla) | 2 (coupons) |
| DEFERRED (Step 6) | 1 (app/urls.py) |

## Is step mein asli cheezein jo B se aayin
1. utils/email_helper.py: send_vendor_order_notification, _order_items_table, admin/status mail ke naye parameters.
   **Bug tha**: B ki order_status_emails note=/store_name= bhejti hai jo A ke function mein nahi the -> TypeError, try/except mein
   dab kar mail bina bataye na jati.
2. customer/views_vendor_portal.py: _clean_product_form(post, files, require_image), _save_new_product(user, force_pending).
   **Bug tha**: vendor app API (views_vendor_api, 5 call sites) in kwargs par TypeError deti.
3. middleware/middleware.py: ShopTrafficMiddleware (settings.MIDDLEWARE mein aap ko dalna hai: "app.middleware.middleware.ShopTrafficMiddleware").
4. views_frontend/__init__.py: "system.traffic_analytics" module register.
5. admin: MasterCategoryAdmin, CategoryAdmin (shop order + AI master), ShopWishlistAdmin, VendorProfile location_verified + action.
6. Templates (A ka naya theme rakha; B ke hooks, sab `{% url ... as x %}` guard ke saath taake Step 6 se pehle bhi page na toote):
   notification bell, verified tick (vendor dashboard / store card / store detail), WhatsApp support (3 order pages),
   vendor dashboard links (rider cash, analytics, quick update, location verify) + delete-account boxes (vendor, rider), sidebar Traffic Analytics.
   Naye partials: _shop_bell, _verified_tick, _wa_support, _delete_account_box (Step 8 ka hissa pehle).

## Jaan boojh kar A rakhi (wajah CSV mein)
- views_modules/* (11): A ki shim, B ki purani monolith copy.
- models, ai, security, store, ledger, i18n, finance/shareholder/purchase views, tests: A newer/superset.
- views.py POS csrf_exempt (A ne security ke liye hataya), signals.py, serviceworker.js, pwa_icons.py, translation.ar.
- customer_portal templates (42): A ka naya theme.

## Aap ke faisle chahiye
1. **Coupon model** (ab bhi PENDING, 3 ImportError isi par): A vs B ka schema alag, dono ka naam "Coupon". Meri raaye: A ka model rakho
   (store FK, starts_on/ends_on), B ke 3 API views (coupon_apply/remove, vendor_coupons) aur 2 admin classes A ke fields par adapt karun.
   B ka vendor-wise "funded_by" / "free_delivery" chahiye to A ke model mein 2 field add honge (nayi migration).
2. Product-offer discount (B ka offer overlay) A ki cart/price mein nahi laga.
3. "Nearest store" sort + location popup (B: geo.py, _location_prompt): A ke views_stores mein nahi. Chahiye to batao.
4. product_delete (B) admin feature: chhoda. Chahiye to batao.
5. frame_embed: A ka rakha (B ki prefix-restriction zyada sakht hai).

## Bacha kaam
- Step 6 (urls) - ab karna zaroori: bohat se B template/API hooks URL names ka intezar kar rahe hain (guarded hain, chhupe rehte hain).
- settings.py (MIDDLEWARE, INSTALLED_APPS, requirements) aap se chahiye.
- Step 4 (makemigrations), 8 (baqi templates/static), 9, 10, 11 pehle jaise.
- Is step ke changed-function bodies line-by-line nahi parhe gaye; unki jaanch imports/signatures/B-only symbols ke zariye hui. Asli tests Step 10 mein.
