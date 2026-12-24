import 'package:flutter/material.dart';

import '../theme.dart';
import '../utils.dart';

/// New Purchase aur New Sale ke mushtarka hisse, taake dono ek jaise dikhein.

/// Icon aur heading wala card.
class SectionCard extends StatelessWidget {
  const SectionCard({super.key, required this.icon, required this.title, required this.children, this.trailing});

  final IconData icon;
  final String title;
  final Widget? trailing;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Card(
        margin: const EdgeInsets.only(bottom: 12),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Row(children: [
              Container(
                padding: const EdgeInsets.all(7),
                decoration: BoxDecoration(
                    color: kPrimary.withValues(alpha: 0.1), borderRadius: BorderRadius.circular(10)),
                child: Icon(icon, size: 18, color: kPrimary),
              ),
              const SizedBox(width: 10),
              Expanded(child: Text(title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: kInk))),
              if (trailing != null) trailing!,
            ]),
            const SizedBox(height: 12),
            ...children,
          ]),
        ),
      );
}

/// List mein shamil ek item: number, naam, "qty x rate", total aur hatane ka button.
class EntryItemTile extends StatelessWidget {
  const EntryItemTile({
    super.key,
    required this.index,
    required this.name,
    required this.detail,
    required this.total,
    required this.onRemove,
    this.onTap,
  });

  final int index;
  final String name, detail;
  final double total;
  final VoidCallback? onRemove, onTap;

  @override
  Widget build(BuildContext context) => Container(
        margin: const EdgeInsets.only(bottom: 8),
        decoration: BoxDecoration(
            color: kBg, borderRadius: BorderRadius.circular(12), border: Border.all(color: kBorder)),
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(10, 8, 2, 8),
            child: Row(children: [
              CircleAvatar(
                radius: 13,
                backgroundColor: Colors.white,
                child: Text('$index', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: kPrimary)),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(name, style: const TextStyle(fontWeight: FontWeight.w700, color: kInk)),
                  Text(detail, style: const TextStyle(fontSize: 13, color: kMuted)),
                ]),
              ),
              const SizedBox(width: 8),
              Text(rs(total), style: const TextStyle(fontWeight: FontWeight.w800, color: kInk)),
              IconButton(tooltip: 'Remove', icon: const Icon(Icons.delete_outline, color: kBad), onPressed: onRemove),
            ]),
          ),
        ),
      );
}

/// Neela total box.
class TotalBox extends StatelessWidget {
  const TotalBox({super.key, required this.label, required this.amount, this.note = ''});

  final String label, note;
  final double amount;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(color: kPrimary.withValues(alpha: 0.08), borderRadius: BorderRadius.circular(14)),
        child: Row(children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(label, style: const TextStyle(fontWeight: FontWeight.w700, color: kInk)),
              if (note.isNotEmpty) Text(note, style: const TextStyle(fontSize: 12, color: kMuted)),
            ]),
          ),
          Text(rs(amount), style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w900, color: kPrimaryDark)),
        ]),
      );
}
