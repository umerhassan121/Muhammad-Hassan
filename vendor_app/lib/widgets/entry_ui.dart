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

/// Product chunne ki list ka ek item.
class PickItem {
  const PickItem({required this.id, required this.name, required this.price, this.stock, this.code = ''});

  final int id;
  final String name, code; // code: serial + barcode
  final double price;
  final double? stock;
}

String plainNum(double v) => v.toStringAsFixed(3).replaceAll(RegExp(r'\.?0+$'), '');

double parseNum(String v) => double.tryParse(v.trim().replaceAll(',', '')) ?? 0;

/// Neeche se khulne wali search list. Chuna hua product id wapas deta hai.
Future<int?> pickProduct(BuildContext context, List<PickItem> items) {
  FocusScope.of(context).unfocus();
  var query = '';
  return showModalBottomSheet<int>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (ctx) => StatefulBuilder(builder: (ctx, refresh) {
      final q = query.trim().toLowerCase();
      final found = items.where((p) => q.isEmpty || '${p.name} ${p.code}'.toLowerCase().contains(q)).toList();
      return Padding(
        padding: EdgeInsets.only(bottom: MediaQuery.of(ctx).viewInsets.bottom),
        child: SizedBox(
          height: MediaQuery.of(ctx).size.height * 0.7,
          child: Column(children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: TextField(
                autofocus: true,
                onChanged: (v) => refresh(() => query = v),
                decoration: const InputDecoration(labelText: 'Product search', prefixIcon: Icon(Icons.search)),
              ),
            ),
            Expanded(
              child: found.isEmpty
                  ? const Center(child: Text('Koi product nahi mila.'))
                  : ListView.separated(
                      itemCount: found.length,
                      separatorBuilder: (_, __) => const Divider(height: 1),
                      itemBuilder: (_, i) {
                        final p = found[i];
                        return ListTile(
                          title: Text(p.name, style: const TextStyle(fontWeight: FontWeight.w700)),
                          subtitle: p.stock == null ? null : Text('Stock: ${plainNum(p.stock!)}',
                              style: TextStyle(color: p.stock! > 0 ? kMuted : kBad)),
                          trailing: Text(rs(p.price), style: const TextStyle(fontWeight: FontWeight.w800)),
                          onTap: () => Navigator.pop(ctx, p.id),
                        );
                      },
                    ),
            ),
          ]),
        ),
      );
    }),
  );
}

/// Dropdown jaisa button jo search list kholta hai.
class ProductField extends StatelessWidget {
  const ProductField({super.key, required this.name, required this.onTap});

  final String? name;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: InputDecorator(
          decoration: const InputDecoration(labelText: 'Product', suffixIcon: Icon(Icons.expand_more)),
          isEmpty: name == null,
          child: name == null ? null : Text(name!, overflow: TextOverflow.ellipsis),
        ),
      );
}

/// Qty field, dono taraf - aur + button.
class QtyField extends StatelessWidget {
  const QtyField({super.key, required this.controller, this.enabled = true, this.onChanged});

  final TextEditingController controller;
  final bool enabled;
  final VoidCallback? onChanged;

  void _step(int by) {
    final v = parseNum(controller.text) + by;
    if (v <= 0) return;
    controller.text = plainNum(v);
    onChanged?.call();
  }

  @override
  Widget build(BuildContext context) => TextField(
        controller: controller,
        enabled: enabled,
        textAlign: TextAlign.center,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        onChanged: (_) => onChanged?.call(),
        decoration: InputDecoration(
          labelText: 'Qty',
          prefixIcon: IconButton(tooltip: 'Kam', icon: const Icon(Icons.remove), onPressed: enabled ? () => _step(-1) : null),
          suffixIcon: IconButton(tooltip: 'Ziada', icon: const Icon(Icons.add), onPressed: enabled ? () => _step(1) : null),
        ),
      );
}

/// Save se pehle khulasa. `rows`: (naam, value). "Haan" par true.
Future<bool> confirmSummary(BuildContext context, String title, List<(String, String)> rows, {String action = 'Save'}) async {
  FocusScope.of(context).unfocus();
  final ok = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          for (final r in rows)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(r.$1, style: const TextStyle(color: kMuted)),
                const SizedBox(width: 12),
                Expanded(child: Text(r.$2, textAlign: TextAlign.end, style: const TextStyle(fontWeight: FontWeight.w800))),
              ]),
            ),
        ]),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Wapas')),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(action)),
      ],
    ),
  );
  return ok == true;
}

/// "Item hata diya" + Undo.
void showUndo(BuildContext context, String name, VoidCallback undo) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(
      content: Text('$name hata diya'),
      duration: const Duration(seconds: 4),
      action: SnackBarAction(label: 'Undo', onPressed: undo),
    ));
}

/// Draft wapas aane par upar wali patti.
class DraftBar extends StatelessWidget {
  const DraftBar({super.key, required this.onClear});

  final VoidCallback? onClear;

  @override
  Widget build(BuildContext context) => Container(
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.fromLTRB(12, 4, 4, 4),
        decoration: BoxDecoration(color: kWarnBg, borderRadius: BorderRadius.circular(12)),
        child: Row(children: [
          const Expanded(child: Text('Adhura bill wapas aa gaya', style: TextStyle(color: kWarn, fontWeight: FontWeight.w700))),
          TextButton(onPressed: onClear, child: const Text('Saaf karein')),
        ]),
      );
}

/// Ek line me: Product | Qty | Price | Total | action.
class EntryRow extends StatelessWidget {
  const EntryRow({super.key, required this.product, required this.qty, required this.price, required this.total, this.action});

  final Widget product, qty, price, total;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Row(children: [
          Expanded(child: product),
          const SizedBox(width: 4),
          SizedBox(width: 46, child: qty),
          const SizedBox(width: 4),
          SizedBox(width: 60, child: price),
          const SizedBox(width: 4),
          SizedBox(width: 56, child: total),
          SizedBox(width: 32, child: action),
        ]),
      );
}

/// Columns ke naam.
class EntryHeader extends StatelessWidget {
  const EntryHeader({super.key, this.price = 'Price'});

  final String price;

  @override
  Widget build(BuildContext context) {
    const st = TextStyle(fontSize: 12, color: kMuted, fontWeight: FontWeight.w700);
    return EntryRow(
      product: const Text('Product', style: st),
      qty: const Text('Qty', textAlign: TextAlign.center, style: st),
      price: Text(price, textAlign: TextAlign.center, style: st),
      total: const Text('Total', textAlign: TextAlign.end, style: st),
    );
  }
}

/// Dabane wala khana (product ya pehle se lagi qty/price).
class EntryCell extends StatelessWidget {
  const EntryCell(this.text, {super.key, this.onTap, this.center = false});

  final String text;
  final VoidCallback? onTap;
  final bool center;

  @override
  Widget build(BuildContext context) => InkWell(
        borderRadius: BorderRadius.circular(10),
        onTap: onTap,
        child: Container(
          height: 48,
          padding: const EdgeInsets.symmetric(horizontal: 6),
          alignment: center ? Alignment.center : Alignment.centerLeft,
          decoration: BoxDecoration(borderRadius: BorderRadius.circular(10), border: Border.all(color: kBorder)),
          child: Text(text, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 13, color: kInk)),
        ),
      );
}

/// Chhota number khana (nayi line ke liye).
class EntryInput extends StatelessWidget {
  const EntryInput({super.key, required this.controller, this.enabled = true, this.onChanged});

  final TextEditingController controller;
  final bool enabled;
  final VoidCallback? onChanged;

  @override
  Widget build(BuildContext context) => SizedBox(
        height: 48,
        child: TextField(
          controller: controller,
          enabled: enabled,
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 14),
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          onChanged: (_) => onChanged?.call(),
          decoration: const InputDecoration(isDense: true, contentPadding: EdgeInsets.symmetric(horizontal: 4, vertical: 14)),
        ),
      );
}

/// Line ka total: bari raqam chhoti ho kar fit hoti hai.
class EntryTotal extends StatelessWidget {
  const EntryTotal(this.amount, {super.key});

  final double amount;

  @override
  Widget build(BuildContext context) => FittedBox(
        fit: BoxFit.scaleDown,
        alignment: Alignment.centerRight,
        child: Text(rs(amount), style: const TextStyle(fontWeight: FontWeight.w800, color: kInk)),
      );
}

class EntryRemove extends StatelessWidget {
  const EntryRemove({super.key, required this.onPressed});

  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) => IconButton(
        tooltip: 'Remove',
        padding: EdgeInsets.zero,
        constraints: const BoxConstraints(minWidth: 32, minHeight: 48),
        icon: const Icon(Icons.close, size: 20, color: kBad),
        onPressed: onPressed,
      );
}
