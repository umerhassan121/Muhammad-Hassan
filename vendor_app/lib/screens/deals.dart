import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Web Step 8 (V-C): Deals - Buy 1 Get 1, Combo, Flash sale. Banana aur band karna.
/// Rules server par (web jaise): ek waqt mein zyada se zyada limit, flash par discount hadd + khatam hone ka waqt,
/// combo ki qeemat normal total se kam. Double-tap se deal do dafa nahi banti (request key).
Future<void> openDealsScreen(BuildContext context) => pushScoped<void>(context, const DealsScreen());

class DealsScreen extends StatefulWidget {
  const DealsScreen({super.key});

  @override
  State<DealsScreen> createState() => _DealsScreenState();
}

class _DealsScreenState extends State<DealsScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  Map<String, dynamic>? _last;
  bool _busy = false;

  Future<void> _create() async {
    final d = _last;
    if (d == null) return;
    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => AppScope(state: AppScope.read(context), child: _DealSheet(data: d)),
    );
    if (ok == true) _key.currentState?.reload();
  }

  Future<void> _end(Map<String, dynamic> deal) async {
    if (_busy) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Deal band karein?'),
        content: Text('"${s(deal['title'])}" customers ko nazar nahi aayegi.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Nahi')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Haan, band karein')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    final st = AppScope.read(context);
    setState(() => _busy = true);
    try {
      final r = await Api.endDeal(toI(deal['id']));
      st.toast(s(r['message']));
      _key.currentState?.reload();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      st.toast(e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _card(Map<String, dynamic> d, {required bool running}) {
    final items = listOfMaps(d['items']);
    final names = items.map((i) => toI(i['qty']) == 1 ? s(i['name']) : '${toI(i['qty'])} x ${s(i['name'])}').join(', ');
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text(s(d['title']), style: const TextStyle(fontWeight: FontWeight.w800))),
            Chip(
              label: Text(s(d['text'])),
              backgroundColor: (running ? kOk : kMuted).withValues(alpha: 0.12),
              labelStyle: TextStyle(color: running ? kOk : kMuted, fontWeight: FontWeight.w700, fontSize: 12),
            ),
          ]),
          Text(names, style: const TextStyle(color: kMuted, fontSize: 13)),
          const SizedBox(height: 4),
          Text(
            s(d['ends_at']).isEmpty ? 'Jab tak aap band na karein' : 'Khatam: ${dateTimeText(s(d['ends_at']))}',
            style: const TextStyle(color: kMuted, fontSize: 12),
          ),
          if (running)
            Align(
              alignment: Alignment.centerRight,
              child: TextButton.icon(
                onPressed: _busy ? null : () => _end(d),
                style: TextButton.styleFrom(foregroundColor: kBad),
                icon: const Icon(Icons.stop_circle_outlined),
                label: const Text('Band karein'),
              ),
            ),
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Deals')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _create,
        icon: const Icon(Icons.add),
        label: const Text('Nayi deal'),
      ),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: () async => _last = await Api.deals(),
        builder: (context, d, reload) {
          final running = listOfMaps(d['running']);
          final others = listOfMaps(d['others']);
          final lim = asMap(d['limits']);
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 90),
            children: [
              Text('Chalti deals: ${running.length} / ${toI(lim['max_active'])}. '
                  'Deal store page aur cart mein customer ko nazar aati hai.',
                  style: const TextStyle(color: kMuted, fontSize: 13)),
              const SizedBox(height: 8),
              if (running.isEmpty && others.isEmpty)
                const EmptyState(icon: Icons.card_giftcard, title: 'Abhi koi deal nahi',
                    message: '"Nayi deal" dabayein: Buy 1 Get 1, Combo ya Flash sale.'),
              for (final x in running) _card(x, running: true),
              if (others.isNotEmpty) ...[
                const Padding(
                  padding: EdgeInsets.fromLTRB(2, 12, 2, 6),
                  child: Text('Purani deals', style: TextStyle(fontWeight: FontWeight.w800)),
                ),
                for (final x in others) _card(x, running: false),
              ],
            ],
          );
        },
      ),
    );
  }
}

class _DealSheet extends StatefulWidget {
  final Map<String, dynamic> data;
  const _DealSheet({required this.data});

  @override
  State<_DealSheet> createState() => _DealSheetState();
}

class _DealSheetState extends State<_DealSheet> {
  String _kind = 'bogo';
  final Set<int> _picked = {};
  final Map<int, int> _qty = {};
  int _hours = 0;
  final TextEditingController _percent = TextEditingController();
  final TextEditingController _title = TextEditingController();
  final TextEditingController _price = TextEditingController();
  final String _reqKey = newRequestKey();
  String _q = '';
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _percent.dispose();
    _title.dispose();
    _price.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final st = AppScope.read(context);
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final r = await Api.createDeal({
        'kind': _kind,
        'product_ids': _picked.toList(),
        'duration': _hours,
        'percent': _percent.text.trim(),
        'title': _title.text.trim(),
        'combo_price': _price.text.trim(),
        'qtys': {for (final id in _picked) '$id': _qty[id] ?? 1},
        'request_key': _reqKey,
      });
      st.toast(s(r['message']));
      if (mounted) Navigator.of(context).pop(true);
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final products = listOfMaps(widget.data['products'])
        .where((p) => _q.isEmpty || s(p['name']).toLowerCase().contains(_q.toLowerCase()))
        .toList();
    final durations = listOfMaps(widget.data['durations']);
    final maxQty = toI(asMap(widget.data['limits'])['combo_max_qty'], 5);
    final maxFlash = toI(asMap(widget.data['limits'])['max_flash'], 90);
    return Padding(
      padding: EdgeInsets.fromLTRB(16, 0, 16, MediaQuery.of(context).viewInsets.bottom + 16),
      child: SizedBox(
        height: MediaQuery.of(context).size.height * 0.85,
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const Text('Nayi deal', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
          const SizedBox(height: 8),
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'bogo', label: Text('1+1 Free')),
              ButtonSegment(value: 'combo', label: Text('Combo')),
              ButtonSegment(value: 'flash', label: Text('Flash')),
            ],
            selected: {_kind},
            onSelectionChanged: _saving
                ? null
                : (v) => setState(() {
                      _kind = v.first;
                      final ds = listOfMaps(widget.data['durations']);
                      if (_kind == 'flash' && _hours == 0 && ds.isNotEmpty) _hours = toI(ds.first['hours']);
                    }),
          ),
          const SizedBox(height: 8),
          Expanded(
            child: ListView(children: [
              Text(switch (_kind) {
                'bogo' => 'Bilkul ek product chunein: customer 1 le to 1 free.',
                'combo' => 'Kam az kam 2 products chunein aur combo ki kam qeemat likhein.',
                _ => 'Ek ya zyada products par 1-$maxFlash% discount, thori der ke liye.',
              }, style: const TextStyle(color: kMuted, fontSize: 13)),
              if (_kind == 'combo')
                TextField(controller: _title, enabled: !_saving, maxLength: 60, decoration: const InputDecoration(labelText: 'Combo ka naam')),
              if (_kind == 'combo')
                TextField(
                  controller: _price,
                  enabled: !_saving,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Combo ki qeemat (Rs)'),
                ),
              if (_kind == 'flash')
                TextField(
                  controller: _percent,
                  enabled: !_saving,
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(labelText: 'Discount %', helperText: '1 se $maxFlash'),
                ),
              DropdownButtonFormField<int>(
                  value: _hours,
                  decoration: InputDecoration(labelText: _kind == 'flash' ? 'Muddat (zaroori)' : 'Muddat'),
                  items: [
                    if (_kind != 'flash') const DropdownMenuItem(value: 0, child: Text('Jab tak main band na karun')),
                    for (final du in durations) DropdownMenuItem(value: toI(du['hours']), child: Text(s(du['label']))),
                  ],
                  onChanged: _saving ? null : (v) => setState(() => _hours = v ?? 0),
                ),
              const SizedBox(height: 8),
              TextField(
                decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Product dhoondein'),
                onChanged: (v) => setState(() => _q = v.trim()),
              ),
              if (products.isEmpty) const Padding(padding: EdgeInsets.all(12), child: Text('Koi approved product nahi mila.')),
              for (final p in products)
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  value: _picked.contains(toI(p['id'])),
                  onChanged: _saving
                      ? null
                      : (v) => setState(() {
                            final id = toI(p['id']);
                            if (v == true) {
                              if (_kind == 'bogo') _picked.clear();
                              _picked.add(id);
                            } else {
                              _picked.remove(id);
                            }
                          }),
                  title: Text(s(p['name'])),
                  subtitle: Text(rs(p['price'])),
                  secondary: (_kind == 'combo' && _picked.contains(toI(p['id'])))
                      ? DropdownButton<int>(
                          value: _qty[toI(p['id'])] ?? 1,
                          items: [for (var i = 1; i <= maxQty; i++) DropdownMenuItem(value: i, child: Text('x$i'))],
                          onChanged: _saving ? null : (v) => setState(() => _qty[toI(p['id'])] = v ?? 1),
                        )
                      : null,
                ),
            ]),
          ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text(_error!, style: const TextStyle(color: kBad, fontWeight: FontWeight.w700)),
            ),
          const SizedBox(height: 8),
          FilledButton(
            onPressed: _saving ? null : _save,
            child: _saving
                ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                : const Text('Deal chalu karein'),
          ),
        ]),
      ),
    );
  }
}
