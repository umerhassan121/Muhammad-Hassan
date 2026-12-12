import 'package:flutter/material.dart';

import '../models/orders.dart';
import '../theme.dart';
import '../utils.dart';

/// Order ki timeline ka ek qadam (dot + line + naam + waqt). Login customer ke order detail aur guest tracking, dono mein.
class OrderStepRow extends StatelessWidget {
  final OrderTimelineStep step;
  final bool last;
  final bool bad;
  const OrderStepRow({required this.step, required this.last, required this.bad});

  @override
  Widget build(BuildContext context) {
    final Color color = bad ? const Color(0xFFB91C1C) : (step.done ? kGreen : kBorder);
    final dot = Container(
      width: 24,
      height: 24,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: step.done ? color : Colors.white,
        border: Border.all(color: step.current && !bad ? kOrange : color, width: step.current ? 3 : 2),
      ),
      child: step.done ? Icon(bad ? Icons.close_rounded : Icons.check_rounded, size: 15, color: Colors.white) : null,
    );
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(
            width: 26,
            child: Column(
              children: [
                dot,
                if (!last) Expanded(child: Container(width: 2, color: step.done ? kGreen : kBorder)),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.only(bottom: 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(step.label,
                      style: TextStyle(
                          fontWeight: step.current ? FontWeight.w900 : FontWeight.w600,
                          color: step.done || step.current ? kInk : kMuted)),
                  if (step.time != null) Text(dateTimeText(step.time), style: const TextStyle(fontSize: 12.5, color: kMuted)),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
