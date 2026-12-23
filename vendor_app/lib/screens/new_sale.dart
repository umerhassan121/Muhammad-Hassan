import 'dart:math';

import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../models/products.dart';
import '../services/api.dart';
import '../utils.dart';
import 'barcode_scan.dart';
import 'counter_history.dart';

/// Server ko UUID chahiye (double sale rokne ke liye).
String newUuid() {
  final r = Random.secure();
  final b = List<int>.generate(16, (_) => r.nextInt(256));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  final h = b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();
  return '${h.substring(0, 8)}-${h.substring(8, 12)}-${h.substring(12, 16)}-${h.substring(16, 20)}-${h.substring(20)}';
}

class _Line {
  final VendorProduct p;
  double qty = 1;
  _Line(this.p);
}

class NewSaleScreen extends StatefulWidget {
  const NewSaleScreen({super.key});

  @override
  State<NewSaleScreen> createState() => _NewSaleScreenState();
}

class _NewSaleScreenState extends State<NewSaleScreen> {
  final _search = TextEditingController();
  final _discount = TextEditingController();
  final _paid = TextEditingController();
  final List<_Line> _cart = [];
  List<VendorProduct> _results = [];
  Map<String, dynamic>? _customer;
  String _method = 'cash';
  bool _busy = false;
  int _searchNo = 0;

  /// Net fail hone par wahi request dobara jati hai, taake do sales na banein.
  Map<String, dynamic>? _pending;

  double get _subtotal => _cart.fold(0, (t, l) => t + l.p.price * l.qty);
  double get _total => max(0.0, _subtotal - (double.tryParse(_discount.text.trim()) ?? 0));

  @override
  void dispose() {
    _search.dispose();
    _discount.dispose();
    _paid.dispose();
    super.dispose();
  }

  void _snack(String t) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(t)));

  Future<void> _find(String q, {bool scanned = false}) async {
    final no = ++_searchNo;
    if (q.trim().isEmpty) {
      setState(() => _results = []);
      return;
    }
    try {
      final page = await Api.products('approved', q: q);
      if (!mounted || no != _searchNo) return;
      final exact = page.products.where((p) => p.barcode == q.trim()).toList();
      if (scanned && exact.length == 1) {
        _add(exact.first);
      } else {
        setState(() => _results = page.products);
        if (page.products.isEmpty) _snack('Koi approved product nahi mila.');
      }
    } on ApiException catch (e) {
      if (mounted) _snack(e.message);
    }
  }

  Future<void> _scan() async {
    final code = await Navigator.push<String>(context, MaterialPageRoute(builder: (_) => const BarcodeScanScreen()));
    if (code != null && mounted) await _find(code, scanned: true);
  }

  void _add(VendorProduct p) {
    if (_pending != null) return;
    setState(() {
      final i = _cart.indexWhere((l) => l.p.id == p.id);
      if (i < 0) {
        _cart.add(_Line(p));
      } else {
        _cart[i].qty += 1;
      }
      _results = [];
      _search.clear();
    });
  }

  Future<void> _editQty(_Line l) async {
    var text = numText(l.qty).replaceAll(',', '');
    final v = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(l.p.name),
        content: TextFormField(
          initialValue: text,
          autofocus: true,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(labelText: 'Quantity'),
          onChanged: (x) => text = x,
        ),
        actions: [TextButton(onPressed: () => Navigator.pop(ctx, text), child: const Text('OK'))],
      ),
    );
    final q = double.tryParse(v?.trim() ?? '');
    if (q != null && q > 0 && mounted) setState(() => l.qty = q);
  }

  Future<void> _pickCustomer() async {
    final c = await Navigator.push<Map<String, dynamic>>(
        context, MaterialPageRoute(builder: (_) => const CounterCustomersScreen(pick: true)));
    if (c != null && mounted) setState(() => _customer = c);
  }

  Future<void> _save() async {
    if (_busy) return;
    if (_method == 'udhaar' && _customer == null) {
      _snack('Udhaar ke liye customer chunein.');
      return;
    }
    _pending ??= {
      'client_uuid': newUuid(),
      'payment_method': _method,
      'customer_id': _customer?['id'],
      'discount': _discount.text.trim(),
      'paid': _paid.text.trim(),
      'items': [for (final l in _cart) {'product_id': l.p.id, 'qty': l.qty, 'price': l.p.price}],
    };
    setState(() => _busy = true);
    try {
      final d = await Api.counterSave(_pending!);
      if (!mounted) return;
      final sale = Map<String, dynamic>.from(d['sale'] as Map);
      setState(() {
        _pending = null;
        _cart.clear();
        _customer = null;
        _discount.clear();
        _paid.clear();
        _method = 'cash';
      });
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('Sale #${sale['sale_no']} save ho gayi'),
          content: Text('Total: ${rs(sale['total'])}'),
          actions: [
            TextButton(onPressed: () => Share.share(receiptText(sale)), child: const Text('Share receipt')),
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('OK')),
          ],
        ),
      );
    } on ApiException catch (e) {
      if (!mounted) return;
      final unsure = e.status == 0 || e.status >= 500 || e.code == 'network';
      if (!unsure) _pending = null; // server ne saaf mana kiya: cart badal sakte hain
      _snack(unsure ? '${e.message} Dobara "Retry" dabayen.' : e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final locked = _busy || _pending != null;
    return PopScope(
      canPop: !locked,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _snack('Sale ka jawab nahi aaya. Pehle Retry karein.');
      },
      child: Scaffold(
        appBar: AppBar(title: const Text('New Sale'), actions: [
          IconButton(
              tooltip: 'Purani sales',
              icon: const Icon(Icons.history),
              onPressed: () => Navigator.push(
                  context, MaterialPageRoute(builder: (_) => const CounterHistoryScreen()))),
          IconButton(
              tooltip: 'Udhaar khata',
              icon: const Icon(Icons.menu_book),
              onPressed: () => Navigator.push(
                  context, MaterialPageRoute(builder: (_) => const CounterCustomersScreen()))),
        ]),
        body: AbsorbPointer(
          absorbing: locked,
          child: ListView(padding: const EdgeInsets.all(12), children: [
            TextField(
              controller: _search,
              textInputAction: TextInputAction.search,
              onSubmitted: _find,
              decoration: InputDecoration(
                  labelText: 'Product naam ya barcode',
                  border: const OutlineInputBorder(),
                  suffixIcon: IconButton(icon: const Icon(Icons.qr_code_scanner), onPressed: _scan)),
            ),
            for (final p in _results)
              ListTile(
                  title: Text(p.name),
                  subtitle: Text('${rs(p.price)} · stock ${numText(p.stock)}'),
                  trailing: const Icon(Icons.add),
                  onTap: () => _add(p)),
            const Divider(),
            for (final l in _cart)
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(l.p.name),
                subtitle: Text('${numText(l.qty)} x ${rs(l.p.price)} = ${rs(l.p.price * l.qty)}'),
                onTap: () => _editQty(l),
                trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                  IconButton(
                      icon: const Icon(Icons.remove),
                      onPressed: () => setState(() => l.qty > 1 ? l.qty -= 1 : _cart.remove(l))),
                  IconButton(icon: const Icon(Icons.add), onPressed: () => setState(() => l.qty += 1)),
                ]),
              ),
            TextField(
                controller: _discount,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) => setState(() {}),
                decoration: const InputDecoration(labelText: 'Discount (Rs)')),
            const SizedBox(height: 12),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'cash', label: Text('Cash')),
                ButtonSegment(value: 'online', label: Text('Online')),
                ButtonSegment(value: 'udhaar', label: Text('Udhaar')),
              ],
              selected: {_method},
              onSelectionChanged: (v) => setState(() => _method = v.first),
            ),
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.person),
              title: Text(_customer == null ? 'Walk-in customer' : '${_customer!['name']}'),
              trailing: _customer == null
                  ? null
                  : IconButton(icon: const Icon(Icons.close), onPressed: () => setState(() => _customer = null)),
              onTap: _pickCustomer,
            ),
            if (_method == 'udhaar')
              TextField(
                  controller: _paid,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: const InputDecoration(labelText: 'Abhi kitne wasool hue (optional)')),
          ]),
        ),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: FilledButton(
              onPressed: _busy || _cart.isEmpty ? null : _save,
              child: Text(_busy ? 'Saving...' : '${_pending != null ? 'Retry' : 'Save Sale'} · ${rs(_total)}'),
            ),
          ),
        ),
      ),
    );
  }
}
