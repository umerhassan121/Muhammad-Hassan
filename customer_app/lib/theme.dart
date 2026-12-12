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

/// Status / alert ke rang (pehle screens mein alag alag hex ya Colors.red.shadeXXX the; ab sab yahan se).
const Color kDanger = Color(0xFFB91C1C);       // error, closed, logout, delete
const Color kDangerSoft = Color(0xFFFEE2E2);
const Color kWarn = Color(0xFFB45309);         // low stock, warning
const Color kWarnDark = Color(0xFF92400E);
const Color kWarnSoft = Color(0xFFFEF3C7);
const Color kInfo = Color(0xFF2563EB);         // verified tick, info
const Color kInfoSoft = Color(0xFFEAF2FF);
const Color kNeutralSoft = Color(0xFFF3F4F6);

/// Fonts (assets/fonts/, pubspec.yaml mein declared). Body = DM Sans, headings = Fraunces (site jaisa).
const String kBodyFont = 'DMSans';
const String kHeadingFont = 'Fraunces';
/// Urdu font (assets/fonts/). English fonts mein Urdu harf na hon to yahi chalta hai.
const String kUrduFont = 'JameelNoori';

/// Heading ka style (Fraunces). Screens mein heading ke liye ye use karein, alag fontFamily na likhein.
TextStyle headingStyle({double size = 20, Color color = kInk, double? height}) => TextStyle(
      fontFamily: kHeadingFont,
      fontSize: size,
      fontWeight: FontWeight.w600,
      letterSpacing: -0.2,
      color: color,
      height: height,
      fontFamilyFallback: const [kUrduFont],
    );

/// Spacing (8 dp grid) aur radius.
const double kGap4 = 4;
const double kGap8 = 8;
const double kGap12 = 12;
const double kGap16 = 16;
const double kGap24 = 24;
const double kRadius14 = 14;
const double kRadius16 = 16;

/// Web ka "hard shadow" (3px 3px 0 ink): bina blur ke, is liye kam RAM wale phone par bhi halka.
const List<BoxShadow> kHardShadow = [
  BoxShadow(color: kInk, blurRadius: 0, offset: Offset(3, 3)),
];

/// Pehle ke naam se bhi chalta hai (purani screens badli nahi gayin); ab web jaisa hard shadow.
const List<BoxShadow> kSoftShadow = kHardShadow;

ThemeData buildTheme({bool urdu = false}) {
  final scheme = ColorScheme.fromSeed(seedColor: kOrange, brightness: Brightness.light).copyWith(
    primary: kOrange,
    onPrimary: Colors.white,
    secondary: kGreen,
    onSecondary: Colors.white,
    surface: Colors.white,
  );
  OutlineInputBorder border(Color c, [double w = 1]) =>
      OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide(color: c, width: w));
  final base = ThemeData(
    useMaterial3: true,
    fontFamily: kBodyFont,
    fontFamilyFallback: const [kUrduFont],
    colorScheme: scheme,
    scaffoldBackgroundColor: kBg,
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.white,
      foregroundColor: kInk,
      elevation: 0,
      scrolledUnderElevation: 0,
      surfaceTintColor: Colors.transparent,
      shape: Border(bottom: BorderSide(color: kBorder)),
      centerTitle: false,
      titleTextStyle: TextStyle(
          fontFamily: kHeadingFont, fontFamilyFallback: [kUrduFont], fontSize: 20, fontWeight: FontWeight.w600, letterSpacing: -0.2, color: kInk),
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
      errorBorder: border(kDanger),
      focusedErrorBorder: border(kDanger, 1.6),
    ),
    checkboxTheme: CheckboxThemeData(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(5)),
    ),
    // Neeche ki bar: patli safed dock, active tab ke icon ke peeche chhoti pill (site jaisa).
    navigationBarTheme: NavigationBarThemeData(
      height: 62,
      elevation: 0,
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.transparent,
      indicatorColor: kOrange.withValues(alpha: 0.15),
      indicatorShape: const StadiumBorder(),
      labelTextStyle: WidgetStateProperty.resolveWith((states) => TextStyle(
            fontSize: 11.5,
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
    // Cart / bell ka badge brand rang mein (default laal tha)
    badgeTheme: const BadgeThemeData(backgroundColor: kOrange, textColor: Colors.white),
  );

  // Headings Fraunces mein (site jaisa), baqi sab DM Sans.
  final tt = base.textTheme;
  TextStyle? h(TextStyle? s) => s?.copyWith(fontFamily: kHeadingFont, fontWeight: FontWeight.w600, letterSpacing: -0.2);
  final t = base.copyWith(
    textTheme: tt.copyWith(
      displayLarge: h(tt.displayLarge),
      displayMedium: h(tt.displayMedium),
      displaySmall: h(tt.displaySmall),
      headlineLarge: h(tt.headlineLarge),
      headlineMedium: h(tt.headlineMedium),
      headlineSmall: h(tt.headlineSmall),
      titleLarge: h(tt.titleLarge),
    ),
  );
  if (!urdu) return t;
  // Nastaliq: line height 1.8, bottom bar thori unchi
  TextStyle? u(TextStyle? x) => x?.copyWith(fontFamily: kUrduFont, height: 1.8, letterSpacing: 0);
  final x = t.textTheme;
  return t.copyWith(
    textTheme: x.copyWith(
      headlineLarge: u(x.headlineLarge),
      headlineMedium: u(x.headlineMedium),
      headlineSmall: u(x.headlineSmall),
      titleLarge: u(x.titleLarge),
      titleMedium: u(x.titleMedium),
      titleSmall: u(x.titleSmall),
      bodyLarge: u(x.bodyLarge),
      bodyMedium: u(x.bodyMedium),
      bodySmall: u(x.bodySmall),
      labelLarge: u(x.labelLarge),
    ),
    navigationBarTheme: t.navigationBarTheme.copyWith(height: 76),
  );
}
