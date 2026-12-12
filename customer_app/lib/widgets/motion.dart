import 'package:flutter/material.dart';

/// Phase 9: chhoti animations (200-250 ms). Phone mein animations band hon to ye bhi band.
class FadeIn extends StatelessWidget {
  final Widget child;
  const FadeIn({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) return child;
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: const Duration(milliseconds: 220),
      builder: (_, v, c) => Opacity(opacity: v, child: c),
      child: child,
    );
  }
}

/// Dabane par halka sa chhota hota hai.
class PressScale extends StatefulWidget {
  final Widget child;
  const PressScale({super.key, required this.child});

  @override
  State<PressScale> createState() => _PressScaleState();
}

class _PressScaleState extends State<PressScale> {
  bool _down = false;
  void _set(bool v) => setState(() => _down = v);

  @override
  Widget build(BuildContext context) => Listener(
        onPointerDown: (_) => _set(true),
        onPointerUp: (_) => _set(false),
        onPointerCancel: (_) => _set(false),
        child: AnimatedScale(
            scale: _down ? 0.97 : 1, duration: const Duration(milliseconds: 100), child: widget.child),
      );
}
