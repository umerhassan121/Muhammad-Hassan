import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';
import 'product_form.dart';

/// Web Step 7 (V-B): Menu quality - score aur kam photo / description / naam wale items ki list.
/// Hisaab server par (web jaisa). "Theek karein" product edit form kholta hai.
Future<void> openMenuQualityScreen(BuildContext context) => pushScoped<void>(context, const MenuQualityScreen());

class MenuQualityScreen extends StatefulWidget {
  const MenuQualityScreen({super.key});

  @override
  State<MenuQualityScreen> createState() => _MenuQualityScreenState();
}

class _MenuQualityScreenState extends State<MenuQualityScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  int? _opening;

  Future<void> _fix(Map<String, dynamic> r) async {
    final id = toI(r['id']);
    if (_opening != null) return;
    final st = AppScope.read(context);
    final nav = Navigator.of(context);
    setState(() => _opening = id);
    try {
      final page = await Api.products('all', q: s(r['name']));
      final p = page.products.where((x) => x.id == id).firstOrNull;
      if (p == null) {
        st.toast('Not found in the product list. Open it from the Products tab.');
        return;
      }
      final saved = await pushProductForm(nav, st, product: p);
      if (saved) _key.currentState?.reload();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      st.toast(e.message);
    } finally {
      if (mounted) setState(() => _opening = null);
    }
  }

  Color _tone(String t) => t == 'good' ? kOk : (t == 'warn' ? kWarn : kBad);

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Menu quality')),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: Api.menuQuality,
        builder: (context, d, reload) {
          final sum = asMap(d['summary']);
          final items = listOfMaps(d['items']);
          final w = asMap(d['weights']);
          final score = sum['score'];
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              if (score == null)
                const EmptyState(icon: Icons.fact_check_outlined, title: 'No items yet',
                    message: 'Add products and the menu score will appear here.')
              else
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(children: [
                          Text('$score', style: TextStyle(fontSize: 40, fontWeight: FontWeight.w900, color: _tone(s(sum['tone'])))),
                          const Text(' / 100', style: TextStyle(color: kMuted)),
                          const Spacer(),
                          Chip(label: Text(s(sum['label'])), backgroundColor: _tone(s(sum['tone'])).withValues(alpha: 0.12)),
                        ]),
                        const SizedBox(height: 6),
                        Text('Menu ${s(sum['complete_pct'])}% complete (${toI(sum['complete'])} / ${toI(sum['items'])} items)'),
                        const SizedBox(height: 6),
                        Text('${toI(sum['missing_photo'])} missing photos, ${toI(sum['missing_desc'])} missing descriptions, '
                            '${toI(sum['bad_name'])} names need fixing.',
                            style: const TextStyle(color: kMuted, fontSize: 13)),
                        const SizedBox(height: 4),
                        Text('Points: photo ${toI(w['photo'])}, description ${toI(w['desc'])}, name ${toI(w['name'])}.',
                            style: const TextStyle(color: kMuted, fontSize: 12)),
                      ],
                    ),
                  ),
                ),
              if (score != null && items.isEmpty)
                const EmptyState(icon: Icons.celebration_outlined, title: 'Well done!', message: 'Every item is complete.'),
              for (final r in items)
                Card(
                  child: ListTile(
                    title: Text(s(r['name']), maxLines: 2, overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontWeight: FontWeight.w700)),
                    subtitle: Text([for (final t in (r['issue_text'] as List? ?? const [])) s(t)].join(' - ')),
                    leading: CircleAvatar(
                      backgroundColor: kWarnBg,
                      child: Text('${toI(r['score'])}', style: const TextStyle(color: kWarn, fontWeight: FontWeight.w800)),
                    ),
                    trailing: _opening == toI(r['id'])
                        ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                        : TextButton(onPressed: () => _fix(r), child: const Text('Fix')),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}
