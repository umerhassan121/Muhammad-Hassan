# Phase 2 - Shared widgets ek jaisa

## Naye widgets (`lib/widgets/`)
- **AppCard**: safed, `kBorder` border, radius 16, optional `shadow` (site ka hard shadow), `onTap` (ripple card ke andar).
- **AppChip**: pill chip (`selected`, `solid`, `icon`, `fontSize`); selected = halka narangi, `solid` = kOrange bhara.

## Kahan lagaya
- `Card(...)` ki jagah `AppCard(...)`: 41 jagah, 21 files (store/order/product cards, order detail, checkout, tracking, help, settings...).
  Shakal pehle jaisi (white, border, radius 16); ab sab ek hi widget se.
- `ChoiceChip/FilterChip` ki jagah `AppChip`: stores_tab (filters, store types), store_detail (menu tabs), offers_screen (store chips).
- `SectionHeader`: heading Fraunces 20; "See all" ke saath chevron.
- `EmptyState`: title Fraunces 20.

## Jaan boojh kar nahi badla
- `order_detail.dart` ka tappable `Card(margin: bottom 8)` aur `order_track.dart` ka elevation wala Card.
- `coupon_tile.dart` (pehle se radius 16 + border + hard shadow, apni rangeen border).
- `rate_order_screen`, `address_form_screen`, `profile_screen`, `search_screen` ke chips (ChoiceChip/FilterChip, alag behaviour).
- Manual `Container + BoxDecoration` cards (76 jagah): Phase 3 se aage screen-by-screen.

## Test
```
cd customer_app && flutter pub get && flutter analyze && flutter test
```
Dekhein: cards pehle jaise, chips pill shape mein, headings Fraunces mein.
