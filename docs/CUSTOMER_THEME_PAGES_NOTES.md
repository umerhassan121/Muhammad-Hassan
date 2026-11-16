# Naya theme (Market Editorial) — saare shop pages par

## Naya / badla
- static/css/shop_theme_pages.css (naya): cream + ink + tangerine theme baqi saare customer pages par — cart, checkout/place order,
  order success, stores, store detail, product detail, login/register/forgot/OTP pages, account, my orders, order detail/tracking,
  wallet, favorites, repeat plans, pro, info pages, public tracking.
- templates/customer_portal/base_shop.html: shop_theme.css ke baad is file ka link (sirf jab path /shop/vendor/ na ho).
- Sirf rang / border / shadow / font. HTML, JS, classes, views, cart/order logic ko haath nahi lagaya.

## Vendor pages
- /shop/vendor/ par yeh file load nahi hoti (wahan .stat-card, .page-header jaisi common classes hain); un par sirf global shop_theme.css lagti hai.

## Dekhna hai
- Hard refresh (Ctrl+F5); deploy par `collectstatic`.
- Cart, checkout, product, store detail, login/register, account, orders, wallet — phone par ek ek dekh lein.
- Rang badalne hon to shop_theme.css ke --t-* tokens.
