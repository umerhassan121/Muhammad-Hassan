import 'package:flutter/material.dart';

import '../services/api.dart';
import '../l10n/strings.dart';

/// Options hon to poochho. false = customer ne band kar diya.
Future<bool> chooseOptions(BuildContext context, int productId) async {
  Api.chosenOptions.remove(productId);
  List<Map<String, dynamic>> groups;
  try {
    groups = await Api.productOptions(productId);
  } catch (_) {
    return true; // server khud jaanch kar error dega
  }
  if (groups.isEmpty || !context.mounted) return context.mounted;
  final picked = <int>{};
  bool active(Map g) => g['parent'] == null || picked.contains(g['parent']);
  Set<int> idsOf(Map g) => {for (final o in g['options'] as List) o['id'] as int};
  final ok = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    builder: (ctx) => StatefulBuilder(builder: (ctx, set) {
      final shown = groups.where(active).toList();
      final ready = shown.every((g) => g['required'] != true || idsOf(g).any(picked.contains));
      final extra = [
        for (final g in shown)
          for (final o in g['options'] as List)
            if (picked.contains(o['id'])) (o['price'] as num)
      ].fold<num>(0, (a, b) => a + b);
      return ListView(shrinkWrap: true, padding: const EdgeInsets.all(12), children: [
        for (final g in shown) ...[
          Text('${g['name']}${g['required'] == true ? ' (required)' : ''}',
              style: const TextStyle(fontWeight: FontWeight.w700)),
          for (final o in g['options'] as List)
            CheckboxListTile(
              title: Text('${o['name']}'),
              subtitle: Text(o['available'] == true ? '+ Rs. ${o['price']}' : trx('Out of stock')),
              value: picked.contains(o['id']),
              onChanged: o['available'] != true
                  ? null
                  : (v) => set(() {
                        final id = o['id'] as int;
                        if (v != true) {
                          picked.remove(id);
                          return;
                        }
                        if (g['multiple'] != true) picked.removeAll(idsOf(g));
                        final max = g['max'] as int;
                        if (g['multiple'] == true && max > 0 && idsOf(g).where(picked.contains).length >= max) return;
                        picked.add(id);
                      }),
            ),
        ],
        FilledButton(
            onPressed: ready ? () => Navigator.pop(ctx, true) : null,
            child: Text('Add (extra Rs. $extra)')),
      ]);
    }),
  );
  if (ok != true) return false;
  // jin sub-groups ka parent hata diya, un ki choice na bhejo
  final valid = {for (final g in groups.where(active)) ...idsOf(g)};
  Api.chosenOptions[productId] = picked.where(valid.contains).toList();
  return context.mounted;
}
