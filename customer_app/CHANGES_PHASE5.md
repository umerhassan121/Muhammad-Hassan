# Phase 5 - Stores, store detail, product detail, search

## Pehle se ho chuka (Phase 2/3)
Store cards, product cards aur menu tabs `AppCard` / `AppChip` mein; stores tab ke filter aur type chips `AppChip`; add-to-cart ki neeche wali patti pehle se sticky thi.

## Kya badla
- **Product detail**: naam aur "Details" / "Similar products" headings Fraunces; qeemat (aur purani qeemat, "saved" badge) ek **halke cream price box** mein (border ke saath); neeche ki Add-to-cart patti se shadow hata kar patli upar ki border (site jaisa).
- **Store detail**: store ka naam bara (Fraunces 22), collapsed bar ka naam aur menu ki category headings Fraunces.
- **Search**: "Recent searches" heading Fraunces.
- Cart, order, API, filter/sort ka logic wahi.

## Nahi badla
- Stores tab ka layout (search + chips + cards pehle se site jaisa), search ke apne filter chips (`_FilterChipTag`), sheets ke "Sort by" / "Category" titles.

## Test
cd customer_app && flutter pub get && flutter analyze && flutter test
