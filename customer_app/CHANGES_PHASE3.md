# Phase 3 - Bottom bar aur app bar

## Kya badla
- **Bottom bar** (`theme.dart`, `screens/shell.dart`): patli (68 -> 62), safed dock, upar patli `kBorder` line, active tab ke peeche chhoti pill (StadiumBorder), labels 11.5. Gesture bar ka SafeArea NavigationBar khud sambhalta hai.
- **Badge** (cart count, notification bell): default laal ki jagah kOrange / safed text (`badgeTheme`).
- **App bar** (sab screens ek saath, theme se): safed, neeche patli `kBorder` line, scroll par tint/shadow nahi.
- **Home app bar**: brand naam ab Fraunces (`headingStyle`).

## Jaan boojh kar nahi kiya
- Orders tab par "order raaste mein hai" ka hara dot: iske liye app state mein active-order ki maloomat chahiye (API/logic), jo UI-only rule ke bahar hai. Chahein to alag se kiya ja sakta hai.
- Home ka area chip (`_LocationHeader`) pehle se maujood hai, wahi rakha. Home ka layout Phase 4 mein.

## Test
cd customer_app && flutter pub get && flutter analyze && flutter test
