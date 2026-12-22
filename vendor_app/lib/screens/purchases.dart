import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Purchases (sirf owner): khareed likhne se server stock khud barhata hai; cancel se kam karta hai.
/// Har naye form ki apni request_key: net atakne par dobara Save dabane se do entry nahi banti.
Future<void> openPurchasesScreen(BuildContext context) => pushScoped<void>(context, const PurchasesScreen());

class PurchasesScreen extends StatefulWidget {
  const PurchasesScreen({super.key});

  @override
  State<PurchasesScreen> createState() => _PurchasesScreenState();
}

class _PurchasesScreenState extends State<PurchasesScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  final TextEditingController _supplier = TextEditingController();
  final TextEditingController _qty = TextEditingController();
  final TextEditingController _cost = TextEditingController();
  final TextEditingController _note = TextEditingController();
  final List<Map<String, dynamic>> _older = []; // page 2 se aage
  int _page = 1;
  bool? _olderHasMore;
  int? _product;
  DateTime _date = DateTime.now();
  String _reqKey = newRequestKey();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _supplier.dispose();
    _qty.dispose();
    _cost.dispose();
    _note.dispose();
    super.dispose();
  }

  /// Form badla to yeh naya kaam hai: nayi key.
  void _changed([String? _]) => _reqKey = newRequestKey();

  Future<Map<String, dynamic>> _load() async {
    final d = await Api.purchases(1);
    _older.clear();
    _page = 1;
    _olderHasMore = null;
    return d;
  }

  Future<void> _run(Future<void> Function() job) async {
    if (_busy) return;
    final st = AppScope.read(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await job();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      if (mounted) {
        setState(() => _error = e.message);
        _key.currentState?.reload(); // net toota ho to list batayegi ke entry bani ya nahi
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _save() async {
    final qty = _qty.text.trim().replaceAll(',', '');
    final cost = _cost.text.trim().replaceAll(',', '');
    if (_product == null || _supplier.text.trim().isEmpty || toD(qty) <= 0 || toD(cost) <= 0) {
      setState(() => _error = 'Choose a product and enter supplier, quantity and unit cost.');
      return;
    }
    final st = AppScope.read(context);
    await _run(() async {
      await Api.addPurchase({
        'product': _product,
        'supplier': _supplier.text.trim(),
        'qty': qty,
        'unit_cost': cost,
        'purchase_date': ymdOf(_date),
        'note': _note.text.trim(),
        'request_key': _reqKey,
      });
      _qty.clear();
      _cost.clear();
      _note.clear();
      _reqKey = newRequestKey();
      st.toast('Purchase saved, stock updated.');
      _key.currentState?.reload();
    });
  }

  Future<void> _cancel(Map<String, dynamic> r) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Cancel purchase?'),
        content: Text('${s(r['product'])}: stock will be reduced by ${_qtyText(r['qty'])}.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Yes')),
        ],
      ),
    );
    if (ok != true) return;
    await _run(() async {
      await Api.cancelPurchase(toI(r['id']));
      _key.currentState?.reload();
    });
  }

  Future<void> _more() => _run(() async {
        final d = await Api.purchases(_page + 1);
        if (!mounted) return;
        setState(() {
          _page += 1;
          _older.addAll(listOfMaps(d['purchases']));
          _olderHasMore = d['has_more'] == true;
        });
      });

  Future<void> _pickDate() async {
    final d = await showDatePicker(context: context, initialDate: _date, firstDate: DateTime(2000), lastDate: DateTime.now());
    if (d != null && mounted) {
      setState(() {
        _date = d;
        _changed();
      });
    }
  }

  /// 0.25 ko "0.25" hi dikhao (numText ek decimal tak gol kar deta hai).
  static String _qtyText(dynamic v) => toD(v).toStringAsFixed(3).replaceAll(RegExp(r'\.?0+$'), '');

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Purchases')),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: _load,
        builder: (context, d, reload) {
          final products = listOfMaps(d['products']);
          final selected = products.any((p) => toI(p['id']) == _product) ? _product : null;
          final rows = [...listOfMaps(d['purchases']), ..._older];
          final hasMore = _olderHasMore ?? d['has_more'] == true;
          final suppliers = (d['suppliers'] as List? ?? const []).map((e) => s(e)).toList();
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    const Text('New purchase', style: TextStyle(fontWeight: FontWeight.w800)),
                    DropdownButtonFormField<int>(
                      value: selected,
                      isExpanded: true,
                      decoration: const InputDecoration(labelText: 'Product'),
                      items: [
                        for (final p in products)
                          DropdownMenuItem(value: toI(p['id']), child: Text(s(p['name']), overflow: TextOverflow.ellipsis)),
                      ],
                      onChanged: _busy
                          ? null
                          : (v) => setState(() {
                                _product = v;
                                _changed();
                              }),
                    ),
                    TextField(controller: _supplier, enabled: !_busy, maxLength: 100, onChanged: _changed,
                        decoration: const InputDecoration(labelText: 'Supplier', counterText: '')),
                    if (suppliers.isNotEmpty)
                      Wrap(spacing: 6, children: [
                        for (final n in suppliers.take(6))
                          ActionChip(
                            label: Text(n),
                            onPressed: _busy
                                ? null
                                : () {
                                    _supplier.text = n;
                                    _changed();
                                  },
                          ),
                      ]),
                    TextField(controller: _qty, enabled: !_busy, onChanged: _changed,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Quantity')),
                    TextField(controller: _cost, enabled: !_busy, onChanged: _changed,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Unit cost (Rs)')),
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text('Date: ${dateText(ymdOf(_date))}'),
                      trailing: const Icon(Icons.calendar_today_outlined),
                      onTap: _busy ? null : _pickDate,
                    ),
                    TextField(controller: _note, enabled: !_busy, maxLength: 200, onChanged: _changed,
                        decoration: const InputDecoration(labelText: 'Note (optional)')),
                    if (_error != null)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 6),
                        child: Text(_error!, style: const TextStyle(color: kBad, fontWeight: FontWeight.w700)),
                      ),
                    FilledButton(
                      onPressed: _busy ? null : _save,
                      child: _busy
                          ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                          : const Text('Save purchase'),
                    ),
                  ]),
                ),
              ),
              const Padding(
                padding: EdgeInsets.fromLTRB(2, 12, 2, 4),
                child: Text('History', style: TextStyle(fontWeight: FontWeight.w800)),
              ),
              if (rows.isEmpty)
                const EmptyState(icon: Icons.shopping_cart_outlined, title: 'No purchases yet')
              else
                for (final r in rows)
                  Card(
                    child: ListTile(
                      title: Text(s(r['product']), style: const TextStyle(fontWeight: FontWeight.w800)),
                      subtitle: Text('${dateText(s(r['date']))}  -  ${s(r['supplier'])}\n'
                          '${_qtyText(r['qty'])} x ${rs(r['unit_cost'])} = ${rs(r['total'])}'),
                      isThreeLine: true,
                      trailing: r['cancelled'] == true
                          ? const Text('Cancelled', style: TextStyle(color: kMuted))
                          : TextButton(onPressed: _busy ? null : () => _cancel(r), child: const Text('Cancel')),
                    ),
                  ),
              if (hasMore) TextButton(onPressed: _busy ? null : _more, child: const Text('Load more')),
            ],
          );
        },
      ),
    );
  }
}
