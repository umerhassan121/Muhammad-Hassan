# Step 6 report (URLs)

Base: MH_merged_step7.zip. Django yahan install nahi tha, isliye `manage.py check` / URL resolve test NAHI chala.
Jo check hua: AST se dono urls files parse, route/name diff, view-module/function maujoodgi, A-patterns se shadowing, template `{% url %}` names.

## Kya hua
| Cheez | Tadaad |
|---|---|
| A ke routes (urls.py, pehle) | 1069 (koi route badla/hataya nahi, diff mein sirf import line `include` ke liye badli) |
| B ke routes | 1027, jin mein 153 A mein nahi the |
| Add: API (`app/urls_api.py`, `path('', include('app.urls_api'))`) | 119 (customer 58, vendor 44, rider 17) |
| Add: web routes (`app/urls.py` ke aakhir mein) | 23 (Step 9 mein vendor_review_reply hata diya, A ka vendor_reply_review same path par hai): traffic-analytics x7, banner click, vendor location/analytics/export/quick-update/rider-cash x2/review-reply, vendor+rider account delete, privacy-policy, delete-account, order live location, favorite-stores x2, set/clear location |
| Ab total | 1213 routes (1094 + 119), URL name clash 0 |

## Jaan boojh kar chhode (A mein barabar maujood ya faisla baqi)
- A rakha: `wishlist_view/toggle` (A: favourites, `wishlist_toggle` ka naam A ke templates use karte hain), `customer_reset_password`/`customer_forgot_verify` (A: reset_password), `remove_from_cart` int-version, 6 same-path routes (vendor_reviews, rider location, account/delete, reorder, coupon apply/remove).
- `product_delete` (pehle se chhoda hua faisla).
- Coupon web routes x4 (vendor_coupons, toggle, delete, my_coupons): coupon faisle tak.

## Coupon abhi bhi rukawat hai
`views_vendor_api` (44 routes) aur `views_customer_checkout` (4 routes) ye cheezein import karte hain jo A ke `views_coupons.py` mein nahi: `_throttled`, `MAX_VENDOR_COUPONS`, `_clean_vendor_coupon`.
Site na tootay isliye `urls_api.py` mein in 2 modules ka import `try/except ImportError` mein hai: fail ho to unke 48 routes skip ho jate hain aur logger.error aata hai. **Coupon faisla hone par ye guard hata dena hai.**
Yaad rahe: A ka `customer/coupons.py` mein `evaluate`, `normalize_code`, `available_for_customer`, `apply_to_new_order` bhi nahi, to coupon wale API endpoints (checkout, customer coupons) chalne par AttributeError denge.

## Check ke nateeje
- Naye routes mein A ke kisi purane pattern se shadowing: 0.
- `app/_legacy_aliases.py` B ke flat imports (shop_traffic, vendor_push, decorators ...) ko cover karta hai.
- Templates ke `{% url %}` names: B ke hooks sab resolve. 45 purane names (agri_*, loan_*, subscription/client_*, coupon_* in vendors/coupons.html ...) A mein pehle se unresolved hain, Step 6 se related nahi.
- Settings.py abhi bhi chahiye: ShopTrafficMiddleware, push apps, INSTALLED_APPS.

## Aap ke faisle
1. Coupon: A ka model rakhun (meri raaye) ya B ka? Isi par 48 API routes ka guard hatna hai.
2. Wishlist: B ka ShopWishlist web page chahiye, ya A ka favourites kafi hai? (API favorites B ke ShopWishlist par chalti hai.)
