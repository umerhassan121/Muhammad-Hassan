# Step 8 report (templates, static, scripts)

Django nahi chala. Check: har copy hue template ke extends/include maujood, `{% url %}` names, `{% load %}` libraries, parent blocks.

## Copy hua (46 files)
| Cheez | Files |
|---|---|
| templates/store_issue/ | 26 (A ke views inhein render karte hain, A ki zip mein templates nahi the) |
| templates/legal/ | 3 (_legal_base, privacy_policy, delete_account) |
| templates/system/traffic_analytics.html | 1 |
| customer_portal | 5: favorite_stores, vendor/analytics, quick_update, rider_cash, location_verify |
| static/icons/*.png | 11 (A ka manifest.json inhein maangta tha, A mein nahi thin) |
| scripts/ci/*.sh | 3 |

## Chhoda
wishlist.html, coupons.html, vendor/coupons.html, _location_prompt.html, auth/{forgot_verify,_auth_style,_auth_messages}, _password_toggle, "components (1)/" (duplicate folder), scripts/utilities/apply_raw_storage.py (A ke models badalti hai: Step 4 ke saath faisla). serviceworker.js A ka.

## Nateeje
- extends/include: sab maujood. `{% load %}`: sab libraries maujood.
- Block warnings (nuksan nahi): `page_title` (A aur B ke base.html dono mein nahi), `bottom_nav` (A ke base_shop mein nahi).
- **Bada masla: `store_*` ke URL routes dono projects mein nahi hain.** A ke 38 views (store_dashboard, store_issue_*, store_transfer_*, store_count_*, store_request_*, store_return_*, store_profile_*, store_settings, store_access, store_receipts) aur ab un ke templates maujood hain, lekin `urls.py` mein koi `path()` nahi. Templates 36 url names (store_issue_list, store_transfer_print ...) ka intezar kar rahe hain; redirect('store_issue_list') NoReverseMatch dega. Shayad routes ek aisi file mein thay jo zip mein nahi aayi.
