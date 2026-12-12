import 'package:flutter/material.dart';

import '../theme.dart';

/// Poori app ka ek jaisa card (site jaisa): safed, kBorder border, radius 16, optional hard shadow.
/// Tap karne wala card ho to `onTap` dein (ripple card ki shape ke andar rehti hai).
/// Phase 2: purane `Card(...)` / manual Container+BoxDecoration ki jagah yahi use karein.
class AppCard extends StatelessWidget {
  final Widget child;
  final VoidCallback? onTap;

  /// Null ho to child ko apni hi padding rakhni hoti hai (purane Card jaisa).
  final EdgeInsetsGeometry? padding;

  /// Site ka hard shadow (3px ink, bina blur). Sirf khaas cards ke liye.
  final bool shadow;
  final Color color;
  final Color borderColor;
  final double radius;
  final Clip clipBehavior;

  const AppCard({
    super.key,
    required this.child,
    this.onTap,
    this.padding,
    this.shadow = false,
    this.color = Colors.white,
    this.borderColor = kBorder,
    this.radius = kRadius16,
    this.clipBehavior = Clip.antiAlias,
  });

  @override
  Widget build(BuildContext context) {
    final r = BorderRadius.circular(radius);
    Widget content = child;
    if (padding != null) content = Padding(padding: padding!, child: content);
    if (onTap != null) content = InkWell(onTap: onTap, child: content);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: color,
        borderRadius: r,
        border: Border.all(color: borderColor),
        boxShadow: shadow ? kHardShadow : null,
      ),
      child: Material(
        type: MaterialType.transparency,
        borderRadius: r,
        clipBehavior: clipBehavior,
        child: content,
      ),
    );
  }
}
