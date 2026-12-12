# Phase 4 - Home screen (lib/screens/home_tab.dart)

## Naya order (upar se neeche)
Header + search -> active order -> **banner** -> **trust row** -> **categories** -> store types -> free delivery strip -> stores near you -> favorites -> offers -> coupons -> recently viewed -> most viewed.
(Pehle store types banner se upar thay; ab site ki tarah banner pehle, categories uske baad.)

## Kya badla
- **Trust row (naya, `_TrustRow`)**: pill chips - Cash on delivery, Live order tracking, Help and support (tap par HelpScreen). Sirf wohi cheezen jo app mein sach mein hain.
- **Store types**: `ActionChip` -> `AppChip`.
- **Header**: area ka naam Fraunces mein; "All categories" wale mode ka naam Fraunces mein.
- **No-stores card** aur **coupon card**: `AppCard` (border/radius ek jaisa).
- Data load, API, navigation, scroll/paging ka logic wahi.

## Nahi badla
- Category tiles, banner height (pehle se 3:1 compact), skeleton, product rows/grid.
- Trust row mein WhatsApp ka chip nahi: app mein WhatsApp number ka data nahi mila. Number milne par add ho sakta hai.

## Test
cd customer_app && flutter pub get && flutter analyze && flutter test
