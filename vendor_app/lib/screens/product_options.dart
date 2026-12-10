import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Web Step 7 (V-B): Product ke options (Size, Extras waghera) - group banao, option jodo, "khatam" karo, hatao.
/// Rules web jaise (server par): group / option ki hadd, extra price 0 se 99999.99.
Future<void> openProductOptionsScreen(BuildContext context, int productId, String name) =>
    pushScoped<void>(context, ProductOptionsScreen(productId: productId, name: name));

class ProductOptionsScreen extends StatefulWidget {
  final int productId;
  final String name;
  const ProductOptionsScreen({super.key, required this.productId, required this.name});

  @override
  State<ProductOptionsScreen> createState() => _ProductOptionsScreenState();
}

class _ProductOptionsScreenState extends State<ProductOptionsScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  bool _busy = false;

  /// Server action chalao; kamyab ho to screen taza.
  Future<bool> _do(Map<String, dynamic> body) async {
    if (_busy) return false;
    final st = AppScope.read(context);
    setState(() => _busy = true);
    try {
      final r = await Api.productOptionsAction(widget.productId, body);
      st.toast(s(r['message']));
      _key.currentState?.reload();
      return true;
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return false;
      st.toast(e.message);
      return false;
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _addGroup({int? parentOptionId, String? parentName}) async {
    final name = TextEditingController();
    final maxSel = TextEditingController();
    var kind = 'single';
    var required = false;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setD) => AlertDialog(
          title: Text(parentName == null ? 'Naya group' : 'Sub-choice: $parentName'),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              TextField(controller: name, maxLength: 60, decoration: const InputDecoration(labelText: 'Naam (jaise Size)')),
              DropdownButtonFormField<String>(
                value: kind,
                decoration: const InputDecoration(labelText: 'Qism'),
                items: const [
                  DropdownMenuItem(value: 'single', child: Text('Ek chunna (single)')),
                  DropdownMenuItem(value: 'multiple', child: Text('Kai chunna (multiple)')),
                ],
                onChanged: (v) => setD(() => kind = v ?? 'single'),
              ),
              if (kind == 'multiple')
                TextField(
                  controller: maxSel,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Zyada se zyada kitne (0 = koi hadd nahi)'),
                ),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Zaroori hai'),
                value: required,
                onChanged: (v) => setD(() => required = v ?? false),
              ),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Nahi')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Banayein')),
          ],
        ),
      ),
    );
    if (ok != true) return;
    await _do({
      'action': 'add_group',
      'name': name.text.trim(),
      'kind': kind,
      'max_select': toI(maxSel.text),
      'is_required': required,
      if (parentOptionId != null) 'parent_option_id': parentOptionId,
    });
  }

  Future<void> _addOption(int groupId, String groupName) async {
    final name = TextEditingController();
    final price = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('$groupName: naya option'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: name, maxLength: 60, decoration: const InputDecoration(labelText: 'Naam')),
          TextField(
            controller: price,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'Extra price (khali = 0)', prefixText: 'Rs '),
          ),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Nahi')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Jodein')),
        ],
      ),
    );
    if (ok != true) return;
    await _do({'action': 'add_option', 'group_id': groupId, 'name': name.text.trim(), 'extra_price': price.text.trim()});
  }

  Future<void> _confirm(String title, String msg, Map<String, dynamic> body) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: Text(msg),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Nahi')),
          FilledButton(
              style: FilledButton.styleFrom(backgroundColor: kBad),
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('Haan, hatayein')),
        ],
      ),
    );
    if (ok == true) await _do(body);
  }

  Widget _group(Map<String, dynamic> g, {bool sub = false}) {
    final opts = listOfMaps(g['options']);
    final gid = toI(g['id']);
    final gname = s(g['name']);
    return Card(
      margin: EdgeInsets.only(bottom: 10, left: sub ? 16 : 0),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              Expanded(
                child: Text(gname, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
              ),
              IconButton(
                tooltip: 'Group hatayein',
                icon: const Icon(Icons.delete_outline, color: kBad),
                onPressed: _busy ? null : () => _confirm('Group hatayein?', '"$gname" aur is ke sab options hat jayenge.',
                    {'action': 'delete_group', 'group_id': gid}),
              ),
            ]),
            Text(
              '${g['kind'] == 'multiple' ? 'Kai chunna' : 'Ek chunna'}'
              '${g['is_required'] == true ? ' - zaroori' : ''}'
              '${toI(g['max_select']) > 0 ? ' - max ${toI(g['max_select'])}' : ''}',
              style: const TextStyle(color: kMuted, fontSize: 12),
            ),
            const SizedBox(height: 6),
            if (opts.isEmpty) const Text('Abhi koi option nahi.', style: TextStyle(color: kMuted)),
            for (final o in opts) ...[
              Row(children: [
                Expanded(
                  child: Text(
                    '${s(o['name'])}${toD(o['extra_price']) > 0 ? '  (+${rs(o['extra_price'])})' : ''}',
                    style: TextStyle(
                      fontWeight: FontWeight.w600,
                      decoration: o['is_available'] == true ? null : TextDecoration.lineThrough,
                      color: o['is_available'] == true ? null : kMuted,
                    ),
                  ),
                ),
                Switch(
                  value: o['is_available'] == true,
                  onChanged: _busy ? null : (_) => _do({'action': 'toggle_option', 'option_id': toI(o['id'])}),
                ),
                IconButton(
                  tooltip: 'Option hatayein',
                  icon: const Icon(Icons.close, size: 20),
                  onPressed: _busy
                      ? null
                      : () => _confirm('Option hatayein?', '"${s(o['name'])}" hat jayega.',
                          {'action': 'delete_option', 'option_id': toI(o['id'])}),
                ),
              ]),
              if (!sub)
                for (final c in listOfMaps(o['child_groups'])) _group(c, sub: true),
              if (!sub)
                Align(
                  alignment: Alignment.centerLeft,
                  child: TextButton.icon(
                    onPressed: _busy ? null : () => _addGroup(parentOptionId: toI(o['id']), parentName: s(o['name'])),
                    icon: const Icon(Icons.subdirectory_arrow_right, size: 18),
                    label: Text('"${s(o['name'])}" ke baad sub-choice', style: const TextStyle(fontSize: 12)),
                  ),
                ),
            ],
            TextButton.icon(
              onPressed: _busy ? null : () => _addOption(gid, gname),
              icon: const Icon(Icons.add),
              label: const Text('Option jodein'),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text('Options: ${widget.name}', overflow: TextOverflow.ellipsis)),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _busy ? null : () => _addGroup(),
        icon: const Icon(Icons.add),
        label: const Text('Naya group'),
      ),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: () => Api.productOptions(widget.productId),
        builder: (context, d, reload) {
          final groups = listOfMaps(d['groups']);
          final lim = asMap(d['limits']);
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 90),
            children: [
              Text('Customer product par ye choices dekhta hai (jaise Size, Extras). '
                  'Group zyada se zyada ${toI(lim['groups'])}, har group mein ${toI(lim['options'])} options.',
                  style: const TextStyle(color: kMuted, fontSize: 13)),
              const SizedBox(height: 10),
              if (groups.isEmpty)
                const EmptyState(icon: Icons.tune, title: 'Koi option group nahi',
                    message: '"Naya group" dabayein, phir us mein options jodein.')
              else
                for (final g in groups) _group(g),
            ],
          );
        },
      ),
    );
  }
}
