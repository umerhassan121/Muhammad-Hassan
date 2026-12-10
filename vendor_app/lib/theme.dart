import 'package:flutter/material.dart';

/// Vendor app ka rang: web vendor portal (static/css/vendor.css, --v-*) ke mutabiq.
/// Poore app mein yahi use hota hai - screens mein koi alag hex na likhein.
const Color kPrimary = Color(0xFF2563EB);
const Color kPrimaryDark = Color(0xFF1D4ED8);
const Color kAccent = Color(0xFF7C3AED);
const Color kOk = Color(0xFF15803D);
const Color kOkBg = Color(0xFFECFDF5);
const Color kWarn = Color(0xFF92400E);
const Color kWarnBg = Color(0xFFFFF3CD);
const Color kBad = Color(0xFFB91C1C);
const Color kBadBg = Color(0xFFFEE2E2);
const Color kInfo = Color(0xFF0C5460);
const Color kInfoBg = Color(0xFFD1ECF1);
const Color kInk = Color(0xFF111827);
const Color kMuted = Color(0xFF6B7280);
const Color kBg = Color(0xFFF3F4F6);
const Color kBorder = Color(0xFFE5E7EB);

/// Purane naam (115 jagah istemal): ab neela primary. Naye code mein kPrimary / kPrimaryDark likhein.
const Color kTeal = kPrimary;
const Color kTealDark = kPrimaryDark;

/// Web ka card saya: 0 6px 20px rgba(0,0,0,.06)
const List<BoxShadow> kCardShadow = [
  BoxShadow(color: Color(0x0F000000), blurRadius: 20, offset: Offset(0, 6)),
];

ThemeData buildTheme() {
  final scheme = ColorScheme.fromSeed(seedColor: kPrimary, brightness: Brightness.light);
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: kBg,
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.white,
      foregroundColor: Colors.black87,
      elevation: 0,
      scrolledUnderElevation: 1,
      centerTitle: false,
      titleTextStyle: TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: Colors.black87),
    ),
    cardTheme: CardThemeData(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side: const BorderSide(color: kBorder),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(64, 50),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(64, 46),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(14)),
    ),
    navigationBarTheme: NavigationBarThemeData(
      height: 68,
      backgroundColor: Colors.white,
      indicatorColor: kPrimary.withValues(alpha: 0.15),
      labelTextStyle: WidgetStateProperty.resolveWith((states) => TextStyle(
            fontSize: 12,
            fontWeight: states.contains(WidgetState.selected) ? FontWeight.w800 : FontWeight.w500,
          )),
    ),
    // Phase V17: sab screens par ek jaisi halki transition (Android ki purani zoom ke bajaye)
    pageTransitionsTheme: const PageTransitionsTheme(builders: {
      TargetPlatform.android: FadeUpwardsPageTransitionsBuilder(),
    }),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
  );
}
