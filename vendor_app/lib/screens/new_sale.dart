import 'dart:math';

import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../services/api.dart';
import '../utils.dart';
import '../widgets/entry_ui.dart';
import 'barcode_scan.dart';
import 'counter_history.dart';
import 'returns.dart';

/// Server ko UUID chahiye (double sale rokne ke liye).
String newUuid() {
  final r = Random.secure();
  final b = List<int>.generate(16, (_) => r.nextInt(256));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  final h = b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();
  return '${h.substring(0, 8)}-${h.substring(8, 12)}-${h.substring(12, 16)}-${h.substring(16, 20)}-${h.substring(20)}';
}

class _Item {
  final int id;
  final String name, barcode, serial;
  final double price, sold;
  double stock;

  _Item.fromJson(Map<String, dynamic> m)
      : id = toI(m['id']),
        name = s(m['name']),
        barcode = s(m['barcode']),
        serial = s(m['serial_no']),
        price = toD(m['price']),
        sold = toD(m['sold']),
        stock = toD(m['stock']);

  bool matches(String q) => [name, barcode, serial].any((v) => v.toLowerCase().contains(q));
  bool isCode(String q) => barcode.toLowerCase() == q || serial.toLowerCase() == q;
}

class _Line {
  final _Item p;
  double qty;
  double price; // is sale ka rate (badla ja sakta hai)
  _Line(this.p, this.qty, this.price);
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
  final _focus = FocusNode();
  final _received = TextEditingController();
  List<_Item> _items = [];
  Map<String, dynamic>? _lastSale;
  bool _loading = true;
  String _loadError = '';
  Map<String, dynamic>? _customer;
  String _method = 'cash';
  bool _busy = false;

  /// Net fail hone par wahi request dobara jati hai, taake do sales na banein.
  Map<String, dynamic>? _pending;

  /// Neeche wali line (purchase screen jaisi): product, qty, price, phir +.
  final _qty = TextEditingController();
  final _price = TextEditingController();
  int? _product;
  String? _error;

  static double _parse(String v) => double.tryParse(v.trim().replaceAll(',', '')) ?? 0;
  static String _num(double v) => v.toStringAsFixed(3).replaceAll(RegExp(r'\.?0+$'), '');

  /// Bhari hui line jo abhi + se list mein nahi gayi.
  double get _lineAmount => _product == null ? 0 : _parse(_qty.text) * _parse(_price.text);
  double get _subtotal => _cart.fold(0.0, (t, l) => t + l.price * l.qty) + _lineAmount;
  double get _total => max(0.0, _subtotal - (double.tryParse(_discount.text.trim()) ?? 0));

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _focus.dispose();
    _received.dispose();
    _search.dispose();
    _discount.dispose();
    _paid.dispose();
    _qty.dispose();
    _price.dispose();
    super.dispose();
  }

  void _snack(String t) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(t)));

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _loadError = '';
    });
    try {
      final d = await Api.counterProducts();
      if (!mounted) return;
      _items = [for (final m in listOfMaps(d['products'])) _Item.fromJson(m)];
    } on ApiException catch (e) {
      _loadError = e.message;
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  /// Cart mein ek aur daalo. Wapas: dikhane wala message.
  String _put(_Item p) {
    if (_pending != null) return 'Pehle Retry karein.';
    final i = _cart.indexWhere((l) => l.p.id == p.id);
    final have = i < 0 ? 0.0 : _cart[i].qty;
    final left = p.stock - have;
    if (left <= 0) return '${p.name}: stock khatam hai.';
    final add = left < 1 ? left : 1.0;
    setState(() {
      if (i < 0) {
        _cart.add(_Line(p, add, p.price));
      } else {
        _cart[i].qty += add;
      }
    });
    return '${p.name} x ${numText(have + add)}';
  }

  void _add(_Item p) {
    final before = _cart.fold<double>(0, (t, l) => t + l.qty);
    final msg = _put(p);
    if (_cart.fold<double>(0, (t, l) => t + l.qty) == before) {
      _snack(msg);
      return;
    }
    setState(() {
      _search.clear();
      _error = null;
    });
  }

  /// Product ko neeche wali line mein bharo.
  void _select(int? id) {
    final m = _items.where((p) => p.id == id);
    if (m.isEmpty) return;
    final inCart = _cart.where((l) => l.p.id == id);
    setState(() {
      _product = id;
      _qty.text = m.first.stock > 0 && m.first.stock < 1 ? _num(m.first.stock) : '1';
      _price.text = _num(inCart.isEmpty ? m.first.price : inCart.first.price);
      _search.clear();
      _error = null;
    });
  }

  /// Neeche wali line ko list mein daalo. Kuch ghalat ho to false.
  bool _addLine() {
    final matches = _items.where((p) => p.id == _product);
    final qty = _parse(_qty.text);
    final price = _parse(_price.text);
    if (matches.isEmpty || qty <= 0 || price <= 0) {
      setState(() => _error = 'Product chunein aur quantity aur price likhein.');
      return false;
    }
    final p = matches.first;
    final i = _cart.indexWhere((l) => l.p.id == p.id);
    final have = i < 0 ? 0.0 : _cart[i].qty;
    if (have + qty > p.stock + 1e-9) {
      setState(() => _error = '${p.name}: stock sirf ${_num(p.stock)} hai'
          '${have > 0 ? ' (${_num(have)} list mein hai)' : ''}.');
      return false;
    }
    setState(() {
      if (i < 0) {
        _cart.add(_Line(p, qty, price));
      } else {
        // Server ek product ki ek hi line leta hai: qty jama, price naya wala.
        _cart[i].qty += qty;
        _cart[i].price = price;
      }
      _product = null;
      _qty.clear();
      _price.clear();
      _error = null;
    });
    return true;
  }

  String _addCode(String code) {
    final q = code.trim().toLowerCase();
    final found = _items.where((p) => p.isCode(q));
    return found.isEmpty ? '$code: koi product nahi mila.' : _put(found.first);
  }

  /// Keyboard ka Search / Bluetooth scanner ka Enter: seedha cart mein.
  void _submit(String text) {
    final q = text.trim().toLowerCase();
    if (q.isEmpty) return;
    var found = _items.where((p) => p.isCode(q)).toList();
    if (found.isEmpty) found = _items.where((p) => p.matches(q)).toList();
    if (found.length == 1) {
      _add(found.first);
    } else if (found.isEmpty) {
      _snack('Koi approved product nahi mila.');
    }
    _focus.requestFocus();
  }

  Future<void> _scan() async {
    FocusScope.of(context).unfocus();
    await Navigator.push<void>(context, MaterialPageRoute(builder: (_) => BarcodeScanScreen(onCode: _addCode)));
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
    if (q == null || q <= 0 || !mounted) return;
    if (q > l.p.stock) _snack('Stock sirf ${numText(l.p.stock)} hai.');
    setState(() => l.qty = min(q, l.p.stock));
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
    // Line bhari hai magar + nahi dabaya: usay bhi shamil karo.
    if (_pending == null && (_product != null || _qty.text.trim().isNotEmpty) && !_addLine()) return;
    if (_cart.isEmpty) return;
    _pending ??= {
      'client_uuid': newUuid(),
      'payment_method': _method,
      'customer_id': _customer?['id'],
      'discount': _discount.text.trim(),
      'paid': _paid.text.trim(),
      'items': [for (final l in _cart) {'product_id': l.p.id, 'qty': l.qty, 'price': l.price}],
    };
    setState(() => _busy = true);
    try {
      final d = await Api.counterSave(_pending!);
      if (!mounted) return;
      final sale = Map<String, dynamic>.from(d['sale'] as Map);
      setState(() {
        _pending = null;
        for (final l in _cart) {
          l.p.stock -= l.qty;
        }
        _cart.clear();
        _customer = null;
        _search.clear();
        _discount.clear();
        _paid.clear();
        _received.clear();
        _method = 'cash';
      });
      // Agli sale foran: dialog ki jagah neeche message; receipt upar list mein
      setState(() => _lastSale = sale);
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(
          content: Text('Sale #${sale['sale_no']} save - ${rs(sale['total'])}'),
          duration: const Duration(seconds: 3),
        ));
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
    final q = _search.text.trim().toLowerCase();
    final found = q.isEmpty ? <_Item>[] : _items.where((p) => p.matches(q)).toList();
    final top = _items.where((p) => p.sold > 0 && p.stock > 0).toList()..sort((a, b) => b.sold.compareTo(a.sold));
    if (top.length > 12) top.length = 12;
    final received = double.tryParse(_received.text.trim());
    return PopScope(
      canPop: !locked,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _snack('Sale ka jawab nahi aaya. Pehle Retry karein.');
      },
      child: Scaffold(
        appBar: AppBar(title: const Text('New Sale'), actions: [
          IconButton(
              tooltip: 'Products refresh',
              icon: const Icon(Icons.refresh),
              onPressed: locked || _cart.isNotEmpty ? null : _load),
          IconButton(
              tooltip: 'Sale return',
              icon: const Icon(Icons.assignment_return_outlined),
              onPressed: locked || _cart.isNotEmpty
                  ? null
                  : () async {
                      await Navigator.push<void>(
                          context, MaterialPageRoute(builder: (_) => const ReturnsScreen(purchases: false)));
                      if (mounted) await _load();
                    }),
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
            SectionCard(icon: Icons.inventory_2_outlined, title: 'Products', children: [
            TextField(
              controller: _search,
              focusNode: _focus,
              textInputAction: TextInputAction.search,
              onChanged: (_) => setState(() {}),
              onSubmitted: _submit,
              decoration: InputDecoration(
                  labelText: 'Search naam, serial ya barcode',
                  prefixIcon: const Icon(Icons.search),
                  border: const OutlineInputBorder(),
                  suffixIcon: IconButton(
                      tooltip: 'Lagatar scan', icon: const Icon(Icons.qr_code_scanner), onPressed: _scan)),
            ),
            if (_loading) const LinearProgressIndicator(),
            if (_lastSale != null && _cart.isEmpty && q.isEmpty)
              ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.check_circle_outline),
                  title: Text('Pichli sale #${_lastSale!['sale_no']} - ${rs(_lastSale!['total'])}'),
                  trailing: TextButton(
                      onPressed: () => Share.share(receiptText(_lastSale!)), child: const Text('Receipt'))),
            if (_loadError.isNotEmpty)
              ListTile(
                  title: Text(_loadError),
                  trailing: TextButton(onPressed: _load, child: const Text('Dobara'))),
            if (q.isEmpty && top.isNotEmpty) ...[
              const Padding(
                  padding: EdgeInsets.only(top: 8),
                  child: Text('Ziada bikne wale', style: TextStyle(fontWeight: FontWeight.w800))),
              Wrap(spacing: 8, children: [
                for (final p in top)
                  ActionChip(label: Text('${p.name} - ${rs(p.price)}'), onPressed: () => _add(p)),
              ]),
            ],
            for (final p in found.take(8))
              ListTile(
                  dense: true,
                  title: Text(p.name),
                  subtitle: Text([
                    rs(p.price),
                    'stock ${numText(p.stock)}',
                    if (p.serial.isNotEmpty) 'serial ${p.serial}',
                  ].join(' - ')),
                  trailing: const Icon(Icons.add),
                  onTap: () => _select(p.id)),
            if (q.isNotEmpty && found.isEmpty && !_loading)
              const Padding(padding: EdgeInsets.all(8), child: Text('Koi approved product nahi mila.')),
            const SizedBox(height: 10),
            DropdownButtonFormField<int>(
              value: _items.any((p) => p.id == _product) ? _product : null,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Product'),
              items: [
                for (final p in _items)
                  DropdownMenuItem(value: p.id, child: Text(p.name, overflow: TextOverflow.ellipsis)),
              ],
              onChanged: _select,
            ),
            for (final p in _items.where((p) => p.id == _product))
              Padding(
                  padding: const EdgeInsets.only(top: 4, left: 4),
                  child: Text('Stock: ${_num(p.stock)}')),
            const SizedBox(height: 10),
            Row(children: [
              Expanded(
                child: TextField(
                    controller: _qty,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    onChanged: (_) => setState(() {}),
                    decoration: const InputDecoration(labelText: 'Qty')),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: TextField(
                    controller: _price,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    onChanged: (_) => setState(() {}),
                    decoration: const InputDecoration(labelText: 'Price (Rs)')),
              ),
            ]),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(_error!,
                    style: TextStyle(color: Theme.of(context).colorScheme.error, fontWeight: FontWeight.w700)),
              ),
            const SizedBox(height: 10),
            FilledButton.tonalIcon(onPressed: _addLine, icon: const Icon(Icons.add), label: const Text('Add item')),
            ]),
            if (_cart.isNotEmpty)
              SectionCard(icon: Icons.shopping_bag_outlined, title: 'Items (${_cart.length})', children: [
                for (var n = 0; n < _cart.length; n++)
                  EntryItemTile(
                    index: n + 1,
                    name: _cart[n].p.name,
                    detail: '${_num(_cart[n].qty)} x ${rs(_cart[n].price)}',
                    total: _cart[n].price * _cart[n].qty,
                    onTap: () => _editQty(_cart[n]),
                    onRemove: () => setState(() => _cart.removeAt(n)),
                  ),
              ]),
            SectionCard(icon: Icons.payments_outlined, title: 'Payment', children: [
            TextField(
                controller: _discount,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) => setState(() {}),
                decoration: const InputDecoration(labelText: 'Discount (Rs)', prefixIcon: Icon(Icons.local_offer_outlined))),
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
            if (_method == 'cash') ...[
              TextField(
                  controller: _received,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  onChanged: (_) => setState(() {}),
                  decoration: const InputDecoration(labelText: 'Customer ne diye (optional)')),
              Wrap(spacing: 8, children: [
                for (final n in [100, 500, 1000, 5000])
                  if (n >= _total)
                    ActionChip(label: Text(rs(n)), onPressed: () => setState(() => _received.text = '$n')),
              ]),
              if (received != null)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Text(
                      received >= _total ? 'Wapas karein: ${rs(received - _total)}' : 'Kam hain: ${rs(_total - received)}',
                      style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
                ),
            ],
            if (_method == 'udhaar')
              TextField(
                  controller: _paid,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: const InputDecoration(labelText: 'Abhi kitne wasool hue (optional)')),
            ]),
          ]),
        ),
        bottomNavigationBar: Material(
          color: Colors.white,
          elevation: 8,
          child: SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                TotalBox(
                    label: 'Total',
                    amount: _total,
                    note: '${_cart.length} item(s)'),
                const SizedBox(height: 8),
                FilledButton.icon(
                  onPressed: _busy || (_cart.isEmpty && _product == null) ? null : _save,
                  icon: const Icon(Icons.check),
                  label: Text(_busy ? 'Saving...' : (_pending != null ? 'Retry' : 'Save Sale')),
                ),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}
