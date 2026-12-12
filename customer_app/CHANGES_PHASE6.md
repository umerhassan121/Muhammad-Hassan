# Phase 6 - Cart, checkout, order success, tracking

## Kya badla (sirf shakal)
- **Cart**: neeche ki Checkout patti se bhari shadow hata kar patli upar ki border (product page jaisi); "Total" raqam Fraunces.
- **Checkout** (login aur guest dono step titles): "Address / Payment / Summary" jaise titles Fraunces 20.
- **Order success**: "Order received!" Fraunces 26 (login aur guest dono).
- **Guest tracking**: stage ka title aur "Order progress" Fraunces.
- Cards pehle se `AppCard` (Phase 2), buttons theme ke (ink border), bill summary wahi.

## Nahi badla (jaan boojh kar)
- Order dene, payment, OTP, coupon, address, total / delivery fee ka hisaab: ek line bhi nahi.
- Tracking map (`order_track.dart`) ka elevation wala card, order steps widget.

## Test (guest tests lazmi)
cd customer_app && flutter pub get && flutter analyze && flutter test
Phir phone par: guest order, login order, cart se checkout, tracking.
