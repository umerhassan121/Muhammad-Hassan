import 'dart:convert';
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../services/api.dart';
import '../services/draft.dart';
import '../utils.dart';
import '../widgets/entry_ui.dart';
import 'barcode_scan.dart';
import 'counter_history.dart';
import 'receipt.dart';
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
  const NewSaleScreen({super.key, this.vendorId = 0, this.shopName = ''});

  final int vendorId; // hold bills har vendor ke alag
  final String shopName;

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

  bool _percent = false; // discount % mein
  List<Map<String, dynamic>> _held = [];
  String _lastPhone = '';

  String get _heldKey => 'held_sales_${widget.vendorId}';
  String get _draftKey => 'draft_sale_${widget.vendorId}';
  bool _draftReady = false; // draft parhne se pehle kuch na likho
  bool _restored = false;

  @override
  void setState(VoidCallback fn) {
    super.setState(fn);
    _saveDraft();
  }

  void _saveDraft() {
    if (!_draftReady) return;
    final empty = _cart.isEmpty && _product == null && _pending == null;
    Draft.write(
        _draftKey,
        empty
            ? null
            : {
                'lines': [for (final l in _cart) {'id': l.p.id, 'qty': l.qty, 'price': l.price}],
                'customer': _customer,
                'method': _method,
                'discount': _discount.text,
                'percent': _percent,
                'paid': _paid.text,
                'received': _received.text,
                'product': _product,
                'qty': _qty.text,
                'price': _price.text,
                // Jawab na aaya ho to wahi request dobara jaye: double sale na bane.
                'pending': _pending,
              });
  }

  Future<void> _restoreDraft() async {
    final d = await Draft.read(_draftKey);
    if (!mounted || _draftReady) return;
    if (d == null) {
      _draftReady = true;
      return;
    }
    var changed = false;
    setState(() {
      _pending = d['pending'] == null ? null : Map<String, dynamic>.from(d['pending'] as Map);
      for (final m in listOfMaps(d['lines'])) {
        final found = _items.where((p) => p.id == toI(m['id']));
        if (found.isEmpty) {
          changed = true;
          continue;
        }
        // Atki hui sale ki list waisi hi dikhao (stock shayad kat chuka ho).
        final qty = _pending != null ? toD(m['qty']) : min(toD(m['qty']), found.first.stock);
        if (qty < toD(m['qty'])) changed = true;
        if (qty > 0) _cart.add(_Line(found.first, qty, toD(m['price'])));
      }
      _customer = d['customer'] == null ? null : Map<String, dynamic>.from(d['customer'] as Map);
      _method = '${d['method']}';
      _percent = d['percent'] == true;
      _discount.text = '${d['discount']}';
      _paid.text = '${d['paid']}';
      _received.text = '${d['received']}';
      if (_items.any((p) => p.id == toI(d['product']))) {
        _product = toI(d['product']);
        _qty.text = '${d['qty']}';
        _price.text = '${d['price']}';
      }
      _restored = _cart.isNotEmpty || _product != null || _pending != null;
    });
    _draftReady = true;
    _saveDraft();
    if (changed) _snack('Kuch items ka stock badal gaya: list check karein.');
    await _refreshBalance();
  }

  double get _discountAmount {
    final v = _parse(_discount.text);
    return _percent ? (_subtotal * min(v, 100.0)).round() / 100 : v;
  }

  double get _oldBalance => toD(_customer?['balance']);

  /// Bhari hui line jo abhi + se list mein nahi gayi.
  double get _lineAmount => _product == null ? 0 : _parse(_qty.text) * _parse(_price.text);
  double get _subtotal => _cart.fold(0.0, (t, l) => t + l.price * l.qty) + _lineAmount;
  double get _total => max(0.0, _subtotal - _discountAmount);

  @override
  void initState() {
    super.initState();
    for (final c in [_discount, _paid, _received, _qty, _price]) {
      c.addListener(_saveDraft);
    }
    _load();
    _loadHeld();
  }

  Future<void> _loadHeld() async {
    try {
      final p = await SharedPreferences.getInstance();
      final list = jsonDecode(p.getString(_heldKey) ?? '[]') as List;
      if (mounted) setState(() => _held = [for (final m in list) Map<String, dynamic>.from(m as Map)]);
    } catch (_) {}
  }

  Future<bool> _storeHeld(List<Map<String, dynamic>> list) async {
    try {
      final p = await SharedPreferences.getInstance();
      if (!await p.setString(_heldKey, jsonEncode(list))) return false;
      if (mounted) setState(() => _held = list);
      return true;
    } catch (_) {
      return false;
    }
  }

  void _clearForm() {
    _cart.clear();
    _customer = null;
    _product = null;
    _error = null;
    _percent = false;
    _restored = false;
    _method = 'cash';
    for (final c in [_search, _discount, _paid, _received, _qty, _price]) {
      c.clear();
    }
  }

  /// Bill ko side par rakho (sirf is phone par; stock kam nahi hota).
  Future<void> _hold() async {
    if (_pending != null || _busy) return;
    if ((_product != null || _qty.text.trim().isNotEmpty) && !_addLine()) return;
    if (_cart.isEmpty) return;
    final ok = await _storeHeld([
      ..._held,
      {
        'at': DateTime.now().toIso8601String(),
        'customer': _customer,
        'method': _method,
        'discount': _discount.text,
        'percent': _percent,
        'total': _total,
        'lines': [for (final l in _cart) {'id': l.p.id, 'qty': l.qty, 'price': l.price}],
      }
    ]);
    if (!mounted) return;
    if (ok) setState(_clearForm);
    _snack(ok ? 'Bill hold ho gaya.' : 'Hold nahi ho saka.');
  }

  Future<void> _showHeld() async {
    if (_cart.isNotEmpty || _product != null) {
      _snack('Pehle maujooda bill save ya hold karein.');
      return;
    }
    if (_loading || _loadError.isNotEmpty) {
      _snack('Products load hone dein.');
      return;
    }
    final picked = await showModalBottomSheet<(int, bool)>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => ListView(shrinkWrap: true, children: [
        for (var i = 0; i < _held.length; i++)
          ListTile(
            title: Text(_held[i]['customer'] == null ? 'Walk-in' : '${_held[i]['customer']['name']}'),
            subtitle: Text('${dateTimeText('${_held[i]['at']}')}  -  ${rs(_held[i]['total'])}'),
            onTap: () => Navigator.pop(ctx, (i, true)),
            trailing: IconButton(
                tooltip: 'Delete', icon: const Icon(Icons.delete_outline), onPressed: () => Navigator.pop(ctx, (i, false))),
          ),
      ]),
    );
    if (picked == null || !mounted) return;
    final (index, resume) = picked;
    final bill = _held[index];
    final rest = [..._held]..removeAt(index);
    if (!resume) {
      final ok = await confirmSummary(context, 'Held bill delete karein?', [('Total', rs(bill['total']))],
          action: 'Delete');
      if (ok) await _storeHeld(rest);
      return;
    }
    if (!listOfMaps(bill['lines']).any((m) => _items.any((p) => p.id == toI(m['id']) && p.stock > 0))) {
      _snack('Is bill ke items stock mein nahi. Bill hold hi rahega.');
      return;
    }
    if (!await _storeHeld(rest) || !mounted) return;
    var changed = false;
    setState(() {
      _clearForm();
      for (final m in listOfMaps(bill['lines'])) {
        final found = _items.where((p) => p.id == toI(m['id']));
        final qty = found.isEmpty ? 0.0 : min(toD(m['qty']), found.first.stock);
        if (qty < toD(m['qty'])) changed = true;
        if (qty > 0) _cart.add(_Line(found.first, qty, toD(m['price'])));
      }
      _customer = bill['customer'] == null ? null : Map<String, dynamic>.from(bill['customer'] as Map);
      _method = '${bill['method']}';
      _discount.text = '${bill['discount']}';
      _percent = bill['percent'] == true;
    });
    if (changed) _snack('Kuch items ka stock kam tha: list check karein.');
    await _refreshBalance();
  }

  /// Held bill mein baqaya purana ho sakta hai.
  Future<void> _refreshBalance() async {
    final c = _customer;
    if (c == null) return;
    try {
      final d = await Api.counterCustomers('${c['name']}');
      final now = listOfMaps(d['customers']).where((x) => toI(x['id']) == toI(c['id']));
      if (mounted && now.isNotEmpty && toI(_customer?['id']) == toI(c['id'])) setState(() => _customer = now.first);
    } on ApiException catch (_) {}
  }

  @override
  void dispose() {
    _draftReady = false;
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
      if (!_draftReady) await _restoreDraft();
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

  /// Qty aur price dono badlein.
  Future<void> _editQty(_Line l) async {
    var qtyText = _num(l.qty);
    var priceText = _num(l.price);
    const number = TextInputType.numberWithOptions(decimal: true);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(l.p.name),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            const SizedBox(height: 4),
            TextFormField(
              initialValue: qtyText,
              keyboardType: number,
              decoration: const InputDecoration(labelText: 'Quantity'),
              onChanged: (x) => qtyText = x,
            ),
            const SizedBox(height: 10),
            TextFormField(
              initialValue: priceText,
              keyboardType: number,
              decoration: const InputDecoration(labelText: 'Price (Rs)'),
              onChanged: (x) => priceText = x,
            ),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Wapas')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('OK')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    final q = _parse(qtyText);
    final price = _parse(priceText);
    if (q <= 0 || price <= 0) {
      _snack('Quantity aur price 0 se zyada hon.');
      return;
    }
    if (q > l.p.stock) _snack('Stock sirf ${numText(l.p.stock)} hai.');
    setState(() {
      l.qty = min(q, l.p.stock);
      l.price = price;
    });
  }

  Future<void> _pick() async {
    final id = await pickProduct(context, [
      for (final p in _items)
        PickItem(id: p.id, name: p.name, price: p.price, stock: p.stock, code: '${p.serial} ${p.barcode}'),
    ]);
    if (id != null && mounted) _select(id);
  }

  void _removeLine(int n) {
    final line = _cart[n];
    setState(() => _cart.removeAt(n));
    showUndo(context, line.p.name, () {
      if (!mounted || _busy || _pending != null || _cart.any((l) => l.p.id == line.p.id)) return;
      setState(() => _cart.insert(n > _cart.length ? _cart.length : n, line));
    });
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
    if (_pending == null && _percent && _parse(_discount.text) > 100) {
      _snack('Discount 100% se zyada nahi ho sakta.');
      return;
    }
    // Line bhari hai magar + nahi dabaya: usay bhi shamil karo.
    if (_pending == null && (_product != null || _qty.text.trim().isNotEmpty) && !_addLine()) return;
    if (_pending == null && _cart.isEmpty) return;
    if (_pending == null) {
      final paid = _method == 'udhaar' ? _parse(_paid.text) : _total;
      final ok = await confirmSummary(context, 'Sale save karein?', [
        ('Customer', _customer == null ? 'Walk-in' : '${_customer!['name']}'),
        ('Items', '${_cart.length}'),
        if (_discountAmount > 0) ('Discount', rs(_discountAmount)),
        ('Total', rs(_total)),
        ('Payment', _method == 'cash' ? 'Cash' : _method == 'online' ? 'Online' : 'Udhaar'),
        if (_method == 'udhaar') ('Wasool', rs(paid)),
        if (_method == 'udhaar') ('Is bill ka baqi', rs(_total - paid)),
        if (_method == 'udhaar') ('Pichla baqaya', rs(_oldBalance)),
        if (_method == 'udhaar') ('Naya baqaya', rs(_oldBalance + _total - paid)),
      ]);
      if (!ok || !mounted || _busy) return;
      ScaffoldMessenger.of(context).hideCurrentSnackBar();
    }
    _pending ??= {
      'client_uuid': newUuid(),
      'payment_method': _method,
      'customer_id': _customer?['id'],
      'discount': _percent ? _discountAmount.toStringAsFixed(2) : _discount.text.trim(),
      'paid': _paid.text.trim(),
      'items': [for (final l in _cart) {'product_id': l.p.id, 'qty': l.qty, 'price': l.price}],
    };
    setState(() => _busy = true); // draft mein pending request bhi likhi gayi
    try {
      final d = await Api.counterSave(_pending!);
      if (!mounted) return;
      final sale = Map<String, dynamic>.from(d['sale'] as Map);
      _lastPhone = '${_customer?['phone'] ?? ''}';
      setState(() {
        _pending = null;
        _percent = false;
        _restored = false;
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
      _openReceipt(sale, fresh: true);
    } on ApiException catch (e) {
      if (!mounted) return;
      final unsure = e.status == 0 || e.status >= 500 || e.code == 'network';
      if (!unsure) _pending = null; // server ne saaf mana kiya: cart badal sakte hain
      _snack(unsure ? '${e.message} Dobara "Retry" dabayen.' : e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _openReceipt(Map<String, dynamic> sale, {bool fresh = false}) {
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    Navigator.push<void>(
        context,
        MaterialPageRoute(
            builder: (_) => ReceiptScreen(sale: sale, shopName: widget.shopName, phone: _lastPhone, fresh: fresh)));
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
            if (_restored) DraftBar(onClear: () => setState(_clearForm)),
            if (_held.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: OutlinedButton.icon(
                    onPressed: _showHeld,
                    icon: const Icon(Icons.pause_circle_outline),
                    label: Text('Held bills (${_held.length})')),
              ),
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
                      onPressed: () => _openReceipt(_lastSale!), child: const Text('Receipt'))),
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
            ProductField(
              name: _items.any((p) => p.id == _product) ? _items.firstWhere((p) => p.id == _product).name : null,
              onTap: _pick,
            ),
            for (final p in _items.where((p) => p.id == _product))
              Padding(
                  padding: const EdgeInsets.only(top: 4, left: 4),
                  child: Text('Stock: ${_num(p.stock)}')),
            const SizedBox(height: 10),
            QtyField(controller: _qty, onChanged: () => setState(() {})),
            const SizedBox(height: 10),
            TextField(
                controller: _price,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) => setState(() {}),
                decoration: const InputDecoration(labelText: 'Price (Rs)')),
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
              SectionCard(icon: Icons.shopping_bag_outlined, title: 'Items (${_cart.length})', trailing: TextButton.icon(
                  onPressed: _hold, icon: const Icon(Icons.pause), label: const Text('Hold')), children: [
                for (var n = 0; n < _cart.length; n++)
                  EntryItemTile(
                    index: n + 1,
                    name: _cart[n].p.name,
                    detail: '${_num(_cart[n].qty)} x ${rs(_cart[n].price)}',
                    total: _cart[n].price * _cart[n].qty,
                    onTap: () => _editQty(_cart[n]),
                    onRemove: () => _removeLine(n),
                  ),
              ]),
            SectionCard(icon: Icons.payments_outlined, title: 'Payment', children: [
            TextField(
                controller: _discount,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) => setState(() {}),
                decoration: InputDecoration(
                    labelText: _percent ? 'Discount (%)' : 'Discount (Rs)',
                    prefixIcon: const Icon(Icons.local_offer_outlined),
                    helperText: _percent && _discountAmount > 0 ? '= ${rs(_discountAmount)}' : null)),
            const SizedBox(height: 8),
            SegmentedButton<bool>(
              segments: const [ButtonSegment(value: false, label: Text('Rs')), ButtonSegment(value: true, label: Text('%'))],
              selected: {_percent},
              onSelectionChanged: (v) => setState(() => _percent = v.first),
            ),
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
              subtitle: _customer == null
                  ? null
                  : Text('Pichla baqaya ${rs(_oldBalance)}',
                      style: TextStyle(color: _oldBalance > 0 ? Colors.red : null, fontWeight: FontWeight.w700)),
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
                  onPressed: _busy || (_cart.isEmpty && _product == null && _pending == null) ? null : _save,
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
