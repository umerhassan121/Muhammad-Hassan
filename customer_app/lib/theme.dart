import 'package:flutter/material.dart';

/// Customer app ke rang: web shop theme (static/css/shop_theme.css, "maximal") se liye gaye.
/// Poore app mein yahi rang use hote hain - screens mein koi alag hex na likhein.
/// Web: --t-brand #d9480f, --t-brand-d #9a3412, --t-amber #f59e0b, --t-leaf #2f7d4f,
///      --t-bg #fbf7f0, --t-ink #1c1917, --t-mut #78716c, --t-line #e9e1d4, --t-soft #fff1e6.
const Color kOrange = Color(0xFFD9480F);
const Color kOrangeDark = Color(0xFF9A3412);
const Color kOrangeSoft = Color(0xFFFFF1E6);
const Color kAmber = Color(0xFFF59E0B);
const Color kGreen = Color(0xFF2F7D4F);
const Color kGreenSoft = Color(0xFFE6F3EC);
const Color kInk = Color(0xFF1C1917);
const Color kMuted = Color(0xFF78716C);
const Color kBg = Color(0xFFFBF7F0);
const Color kBorder = Color(0xFFE9E1D4);

/// Web ka "hard shadow" (3px 3px 0 ink): bina blur ke, is liye kam RAM wale phone par bhi halka.
const List<BoxShadow> kHardShadow = [
  BoxShadow(color: kInk, blurRadius: 0, offset: Offset(3, 3)),
];

/// Pehle ke naam se bhi chalta hai (purani screens badli nahi gayin); ab web jaisa hard shadow.
const List<BoxShadow> kSoftShadow = kHardShadow;

ThemeData buildTheme() {
  final scheme = ColorScheme.fromSeed(seedColor: kOrange, brightness: Brightness.light).copyWith(
    primary: kOrange,
    onPrimary: Colors.white,
    secondary: kGreen,
    onSecondary: Colors.white,
    surface: Colors.white,
  );
  OutlineInputBorder border(Color c, [double w = 1]) =>
      OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide(color: c, width: w));
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: kBg,
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.white,
      foregroundColor: kInk,
      elevation: 0,
      scrolledUnderElevation: 1,
      centerTitle: false,
      titleTextStyle: TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: kInk),
    ),
    cardTheme: CardThemeData(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: kBorder),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: kOrange,
        foregroundColor: Colors.white,
        side: const BorderSide(color: kInk, width: 1.5),
        minimumSize: const Size(64, 52),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: kOrangeDark,
        side: const BorderSide(color: kOrange),
        minimumSize: const Size(64, 48),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        foregroundColor: kOrangeDark,
        textStyle: const TextStyle(fontWeight: FontWeight.w700),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
      border: border(kBorder),
      enabledBorder: border(kBorder),
      focusedBorder: border(kOrange, 1.6),
      errorBorder: border(Colors.red.shade400),
      focusedErrorBorder: border(Colors.red.shade600, 1.6),
    ),
    checkboxTheme: CheckboxThemeData(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(5)),
    ),
    navigationBarTheme: NavigationBarThemeData(
      height: 68,
      backgroundColor: Colors.white,
      indicatorColor: kOrange.withValues(alpha: 0.15),
      labelTextStyle: WidgetStateProperty.resolveWith((states) => TextStyle(
            fontSize: 12,
            fontWeight: states.contains(WidgetState.selected) ? FontWeight.w800 : FontWeight.w500,
            color: states.contains(WidgetState.selected) ? kOrangeDark : kMuted,
          )),
      iconTheme: WidgetStateProperty.resolveWith((states) =>
          IconThemeData(color: states.contains(WidgetState.selected) ? kOrangeDark : kMuted)),
    ),
    // Sab screens par ek jaisi halki transition
    pageTransitionsTheme: const PageTransitionsTheme(builders: {
      TargetPlatform.android: FadeUpwardsPageTransitionsBuilder(),
    }),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
    progressIndicatorTheme: const ProgressIndicatorThemeData(color: kOrange),
  );
}
