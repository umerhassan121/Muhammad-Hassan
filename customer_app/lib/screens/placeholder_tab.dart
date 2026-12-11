import 'package:flutter/material.dart';

import '../widgets/empty_state.dart';

/// Jis tab ka kaam abhi baqi hai: "Jald aa raha hai" (aglay phases mein asli screen se badal jayega).
class PlaceholderTab extends StatelessWidget {
  final IconData icon;
  final String title;
  final String message;
  final Widget? action;
  const PlaceholderTab({
    super.key,
    required this.icon,
    required this.title,
    this.message = 'This section is coming soon.',
    this.action,
  });

  @override
  Widget build(BuildContext context) {
    return EmptyState(icon: icon, title: title, message: message, action: action);
  }
}
