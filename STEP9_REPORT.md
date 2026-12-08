# Step 9 report (Flutter apps)

Flutter ka build nahi chalaya (GitHub Actions par hoga). Apps ko badla nahi gaya.

## Copy hua (210 files, 180 Dart)
customer_app (94), vendor_app (68), rider_app (48), project root mein.

## Endpoint check
Teeno apps ke Dart code se 119 unique `/api/...` endpoints nikaal kar merged urls se match kiye (converter-aware regex).
- Match: 119 / 119 (2 ko parsing ki wajah se haath se check kiya: `/api/rider/cash/handovers/` aur `/api/vendor/products/form-data/` dono maujood).
- Apps ke prefix sahi: customer_app -> api/customer, vendor_app -> api/vendor, rider_app -> api/rider.
- Server: https://khanewalconnect.store (API_BASE default). Packages: com.khanewal.riders88.app, com.khanewal.vendor.app, com.khanewal.customer.app.

## Dhyan do
1. **48 API routes abhi coupon guard ke peeche hain** (Step 6). Vendor app (44 routes: orders, products, offers, coupons, reviews, rider-cash ...) aur customer checkout (4) tab tak 404 denge jab tak coupon faisla na ho. Vendor app lagbhag poori is par tiki hai.
2. Naya masla: Step 6 mein jo web route `shop/vendor/reviews/<pk>/reply/` add kiya tha wo A ke `vendor_reply_review` ke same path par tha (kwarg naam alag), is liye kabhi chalta nahi. Hata diya, A ka route chalta hai.
3. Zip mein nahi hain (aap se chahiye): `.github/workflows/` (build_customer_apk, build_vendor_apk, build_vendor_release, build_rider_apk), `google-services.json` (Firebase), android/ios folders (CI banata hai), `docs/CUSTOMER_PHASE3..16.md` jin ka README mein zikar hai.
4. Server-side push (Firebase credentials settings.py mein) chahiye, wo bhi settings.py ke saath.
5. API ke 38 baqi routes (api/notifications, api/chatbot ... ) A ke web ke hain, apps nahi use karti: theek.
