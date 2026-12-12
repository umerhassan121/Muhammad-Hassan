# Phase 1 - Fonts, theme aur rang (site jaisa)

## Kya badla
- **Fonts:** `assets/fonts/` mein DM Sans (400/500/600/700/800/900) aur Fraunces (600). Body = DM Sans, headings = Fraunces.
  Fonts bundle hain (internet ki zaroorat nahi). License: `OFL-DMSans.txt`, `OFL-Fraunces.txt` (SIL OFL 1.1).
  Fraunces abhi sirf weight 600 (latin) hai, headings usi mein.
- **pubspec.yaml:** `fonts:` section; icon/splash ka rang `#E8590C` -> `#D9480F` (theme ke barabar). `tool/patch_notification.py` ka notification rang bhi.
- **lib/theme.dart:** `fontFamily`, headings (`display*`, `headline*`, `titleLarge`, AppBar title) Fraunces mein;
  naye tokens: `kDanger kDangerSoft kWarn kWarnDark kWarnSoft kInfo kInfoSoft kNeutralSoft`;
  spacing `kGap4/8/12/16/24`, radius `kRadius14/16`; helper `headingStyle(size:, color:)`.
- **27 screens/widgets:** `Colors.red/amber/orange/green/blue/grey.shadeXXX` aur hardcoded hex (B91C1C, FEE2E2, B45309, FEF3C7, 92400E, 2563EB, F3F4F6) ko theme tokens se badla.
  Bas rang ka naam badla, UI ka logic nahi.

## Jaan boojh kar nahi chhedha
- Home category tints (`home_tab.dart`), account header gradient, skeleton shades, fav heart/stars, scrims (`Colors.black38/54`), `Colors.white`.
- `assets/icon/app_icon.png` ke andar ka narangi rang (image mein baked hai; theme se thora alag ho sakta hai).

## Test (apne PC par)
```
cd customer_app && flutter pub get && flutter analyze && flutter test
flutter run   # sab text DM Sans, headings Fraunces dikhne chahiyein
```
Icon/splash dobara banane ke liye: `dart run flutter_launcher_icons` aur `dart run flutter_native_splash:create` (CI mein khud chalta hai).
