import 'package:flutter/material.dart';

import '../theme.dart';

/// Poori app ka ek jaisa chip (pill): filters, store types, menu tabs.
/// Selected: `solid` = kOrange bhara hua (safed text), warna halka narangi + narangi border.
class AppChip extends StatelessWidget {
  final String label;
  final bool selected;
  final VoidCallback? onTap;
  final IconData? icon;
  final bool solid;
  final double fontSize;

  const AppChip({
    super.key,
    required this.label,
    this.selected = false,
    this.onTap,
    this.icon,
    this.solid = false,
    this.fontSize = 14,
  });

  @override
  Widget build(BuildContext context) {
    final bg = selected ? (solid ? kOrange : kOrangeSoft) : Colors.white;
    final fg = selected ? (solid ? Colors.white : kOrangeDark) : kInk;
    final shape = StadiumBorder(side: BorderSide(color: selected ? kOrange : kBorder));
    return Semantics(
      button: true,
      selected: selected,
      label: label,
      child: ExcludeSemantics(
        child: Material(
          color: bg,
          shape: shape,
          child: InkWell(
            customBorder: shape,
            onTap: onTap,
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 40),
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    if (icon != null) ...[
                      Icon(icon, size: 18, color: selected && !solid ? kOrangeDark : (selected ? Colors.white : kMuted)),
                      const SizedBox(width: 6),
                    ],
                    Flexible(
                      child: Text(label,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: fontSize, fontWeight: FontWeight.w700, color: fg)),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
