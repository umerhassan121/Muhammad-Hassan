import 'dart:io';

import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../services/draft.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/bill_photo.dart';
import '../widgets/entry_ui.dart';
import '../widgets/load_view.dart';
import 'barcode_scan.dart';
import 'product_form.dart';
import 'purchase_bill.dart';

/// Purchases (sirf owner): khareed likhne se server stock khud barhata hai; cancel se kam karta hai.
/// Ek dafa mein kai products: har item alag purchase ban kar server par jata hai.
/// Har item ki apni request_key: net atakne par dobara Save dabane se do entry nahi banti.
Future<void> openPurchasesScreen(BuildContext context) => pushScoped<void>(context, const PurchasesScreen());

/// List mein pari item jo abhi save nahi hui.
class _Item {
  _Item(this.product, this.name, this.qty, this.cost, this.salePrice, [String? key]) : requestKey = key ?? newRequestKey();

  final String salePrice;

  final int product;
  final String name;
  final String qty;
  final String cost;
  final String requestKey;

  double get total => toD(qty) * toD(cost);
}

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
  final TextEditingController _sale = TextEditingController();
  final TextEditingController _note = TextEditingController();
  final TextEditingController _billNo = TextEditingController();
  final TextEditingController _paid = TextEditingController();
  final Map<String, dynamic> _olderBills = {};
  final List<Map<String, dynamic>> _older = []; // page 2 se aage
  int _page = 1;
  bool? _olderHasMore;
  final List<_Item> _items = [];
  String _draftKey = '';
  bool _draftReady = false; // draft parhne se pehle kuch na likho
  bool _restored = false;

  @override
  void initState() {
    super.initState();
    for (final c in [_supplier, _billNo, _note, _paid, _qty, _cost, _sale]) {
      c.addListener(_saveDraft);
    }
  }

  @override
  void setState(VoidCallback fn) {
    super.setState(fn);
    _saveDraft();
  }

  void _saveDraft() {
    if (!_draftReady) return;
    final empty = _items.isEmpty && _product == null && _qty.text.isEmpty && _cost.text.isEmpty;
    Draft.write(
        _draftKey,
        empty
            ? null
            : {
                'items': [
                  for (final i in _items)
                    {'product': i.product, 'name': i.name, 'qty': i.qty, 'cost': i.cost, 'sale': i.salePrice, 'key': i.requestKey}
                ],
                'bill_key': _billKey,
                'supplier': _supplier.text,
                'bill_no': _billNo.text,
                'note': _note.text,
                'paid': _paid.text,
                'date': ymdOf(_date),
                'product': _product,
                'qty': _qty.text,
                'cost': _cost.text,
                'sale': _sale.text,
                'photo': _photo,
              });
  }

  Future<void> _restoreDraft() async {
    _draftKey = 'draft_purchase_${AppScope.read(context).vendor?.id ?? 0}';
    final d = await Draft.read(_draftKey);
    if (!mounted || _draftReady) return;
    if (d != null) {
      for (final m in listOfMaps(d['items'])) {
        _items.add(_Item(toI(m['product']), s(m['name']), s(m['qty']), s(m['cost']), s(m['sale']), s(m['key'])));
      }
      if (s(d['bill_key']).isNotEmpty) _billKey = s(d['bill_key']);
      _supplier.text = s(d['supplier']);
      _billNo.text = s(d['bill_no']);
      _note.text = s(d['note']);
      _paid.text = s(d['paid']);
      _date = DateTime.tryParse(s(d['date'])) ?? _date;
      if (_productIds.contains(toI(d['product']))) _product = toI(d['product']);
      _qty.text = s(d['qty']);
      _cost.text = s(d['cost']);
      _sale.text = s(d['sale']);
      final photo = s(d['photo']);
      if (photo.isNotEmpty && File(photo).existsSync()) _photo = photo;
      _restored = true;
    }
    _draftReady = true;
  }

  void _clearDraft() {
    setState(() {
      _items.clear();
      _product = null;
      _photo = null;
      _billKey = newRequestKey();
      _date = DateTime.now();
      _restored = false;
      _error = null;
      for (final c in [_supplier, _billNo, _note, _paid, _qty, _cost, _sale]) {
        c.clear();
      }
    });
  }

  String? _photo; // supplier ke bill ki photo (save ke baad upload)
  List<Map<String, dynamic>> _products = [], _dues = [];
  String _billKey = newRequestKey(); // list ke saare items ek bill
  int? _product;
  Set<int> _productIds = {}; // aakhri load ke approved products
  DateTime _date = DateTime.now();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _draftReady = false;
    _supplier.dispose();
    _qty.dispose();
    _cost.dispose();
    _sale.dispose();
    _note.dispose();
    _billNo.dispose();
    _paid.dispose();
    super.dispose();
  }

  Future<Map<String, dynamic>> _load() async {
    final d = await Api.purchases(1);
    _older.clear();
    _olderBills.clear();
    _page = 1;
    _olderHasMore = null;
    _products = listOfMaps(d['products']);
    _dues = listOfMaps(d['supplier_dues']);
    _productIds = listOfMaps(d['products']).map((p) => toI(p['id'])).toSet();
    if (!_draftReady) await _restoreDraft();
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

  String _saleHint(List<Map<String, dynamic>> products) {
    final m = products.where((p) => toI(p['id']) == _product);
    if (m.isEmpty) return 'Shop sale price per unit';
    final now = toD(m.first['price']);
    return now > 0 ? 'Current ${rs(now)}. Leave blank to keep it.' : 'Required: new product';
  }

  /// Neeche wali line ko list mein daalo. Kuch adhura ho to false.
  bool _addItem(List<Map<String, dynamic>> products) {
    final qty = _qty.text.trim().replaceAll(',', '');
    final cost = _cost.text.trim().replaceAll(',', '');
    final matches = products.where((p) => toI(p['id']) == _product);
    if (matches.isEmpty || toD(qty) <= 0 || toD(cost) <= 0) {
      setState(() => _error = 'Choose a product and enter quantity and unit cost.');
      return false;
    }
    final sale = _sale.text.trim().replaceAll(',', '');
    if (sale.isEmpty && toD(matches.first['price']) <= 0) {
      setState(() => _error = 'This is a new product: enter its sale price.');
      return false;
    }
    if (sale.isNotEmpty && toD(sale) < toD(cost)) {
      setState(() => _error = 'Sale price cannot be less than cost.');
      return false;
    }
    setState(() {
      _items.add(_Item(toI(matches.first['id']), s(matches.first['name']), qty, cost, sale));
      _product = null;
      _qty.clear();
      _cost.clear();
      _sale.clear();
      _error = null;
    });
    return true;
  }

  Map<String, dynamic> _productOf(int? id) {
    final m = _products.where((p) => toI(p['id']) == id);
    return m.isEmpty ? <String, dynamic>{} : m.first;
  }

  double _dueOf(String supplier) {
    final m = _dues.where((x) => s(x['supplier']).toLowerCase() == supplier.toLowerCase());
    return m.isEmpty ? 0 : toD(m.first['due']);
  }

  /// Andaza munafa: (sale - cost) x qty. Sale khali ho to mojooda price.
  double _profit(int product, String qty, String cost, String sale) {
    final price = sale.trim().isEmpty ? toD(_productOf(product)['price']) : parseNum(sale);
    return price <= 0 ? 0 : (price - parseNum(cost)) * parseNum(qty);
  }

  double get _itemsProfit =>
      _items.fold<double>(0, (sum, i) => sum + _profit(i.product, i.qty, i.cost, i.salePrice));

  /// Pichla rate aur andaza munafa, cost field ke neeche.
  Widget _rateHint() {
    if (_product == null) return const SizedBox.shrink();
    final last = toD(_productOf(_product)['last_cost']);
    final cost = parseNum(_cost.text);
    final profit = cost > 0 ? _profit(_product!, _qty.text, _cost.text, _sale.text) : 0.0;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (last > 0) Text('Pichla cost rate: ${rs(last)}', style: const TextStyle(color: kMuted)),
      if (last > 0 && cost > last)
        Text('Rate ${rs(cost - last)} barh gaya hai',
            style: const TextStyle(color: kBad, fontWeight: FontWeight.w700)),
      if (profit != 0)
        Text('${profit > 0 ? 'Andaza munafa' : 'Andaza nuqsan'}: ${rs(profit.abs())}',
            style: TextStyle(color: profit > 0 ? kOk : kBad, fontWeight: FontWeight.w700)),
    ]);
  }

  Future<void> _takePhoto() async {
    final path = await pickBillPhoto(context);
    if (path != null && mounted) setState(() => _photo = path);
  }

  Future<void> _save(List<Map<String, dynamic>> products) async {
    if (_busy) return;
    // Line bhari hai magar + nahi dabaya: usay bhi shamil karo.
    final pending = _product != null || _qty.text.trim().isNotEmpty || _cost.text.trim().isNotEmpty;
    if (pending && !_addItem(products)) return;
    if (_items.isEmpty || _supplier.text.trim().isEmpty) {
      setState(() => _error = 'Enter supplier and add at least one item.');
      return;
    }
    final paidText = _paid.text.trim().replaceAll(',', '');
    final paid = toD(paidText, -1);
    if (paidText.isNotEmpty && (paid < 0 || paid > _itemsTotal + 0.001)) {
      setState(() => _error = 'Paid amount cannot be more than the bill total.');
      return;
    }
    final st = AppScope.read(context);
    final supplier = _supplier.text.trim();
    final date = ymdOf(_date);
    final note = _note.text.trim();
    final billNo = _billNo.text.trim();
    final total = _itemsTotal;
    final paidNow = paid > 0 ? paid : 0.0;
    final ok = await confirmSummary(context, 'Purchase save karein?', [
      ('Supplier', supplier),
      ('Items', '${_items.length}'),
      ('Total', rs(total)),
      ('Paid', rs(paidNow)),
      ('Is bill ka baqi', rs(total - paidNow)),
      ('Pichla baqaya', rs(_dueOf(supplier))),
      ('Naya baqaya', rs(_dueOf(supplier) + total - paidNow)),
    ]);
    if (!ok || !mounted) return;
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    var saved = 0;
    await _run(() async {
      // Jo save ho jaye list se nikal jati hai; error par baqi list mein rehti hain.
      while (_items.isNotEmpty) {
        final item = _items.first;
        await Api.addPurchase({
          'product': item.product,
          'supplier': supplier,
          'qty': item.qty,
          'unit_cost': item.cost,
          'sale_price': item.salePrice,
          'purchase_date': date,
          'note': note,
          'request_key': item.requestKey,
          'bill_key': _billKey,
          'bill_no': billNo,
        });
        saved++;
        if (!mounted) return;
        setState(() => _items.removeAt(0));
      }
      final billKey = _billKey;
      _note.clear();
      _billNo.clear();
      _paid.clear();
      _billKey = newRequestKey();
      _restored = false;
      var photoNote = '';
      final photo = _photo;
      if (photo != null) {
        if (mounted) setState(() => _photo = null);
        try {
          await Api.uploadBillPhoto(billKey, File(photo));
        } on ApiException catch (e) {
          if (await st.handleApiError(e)) return;
          photoNote = ' Photo upload nahi hui: History mein bill khol kar lagayein.';
        }
      }
      if (paid > 0) {
        try {
          await Api.payPurchase({'bill_key': billKey, 'amount': paidText, 'request_key': newRequestKey()});
        } on ApiException catch (e) {
          if (await st.handleApiError(e)) return;
          if (mounted) {
            setState(() => _error = 'Items saved, but check the payment in History (use Add payment). ${e.message}$photoNote');
          }
          _key.currentState?.reload();
          return;
        }
      }
      st.toast('$saved item(s) saved, stock updated.$photoNote');
      _key.currentState?.reload();
    });
    if (mounted && _error != null && saved > 0 && _items.isNotEmpty) {
      setState(() => _error = '$saved item(s) saved. The rest are still in the list. $_error');
    }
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
          _olderBills.addAll(asMap(d['bills']));
          _olderHasMore = d['has_more'] == true;
        });
      });

  Future<void> _pickDate() async {
    final d = await showDatePicker(context: context, initialDate: _date, firstDate: DateTime(2000), lastDate: DateTime.now());
    if (d != null && mounted) {
      setState(() => _date = d);
    }
  }

  /// 0.25 ko "0.25" hi dikhao (numText ek decimal tak gol kar deta hai).
  static String _qtyText(dynamic v) => toD(v).toStringAsFixed(3).replaceAll(RegExp(r'\.?0+$'), '');

  Widget _card(List<Widget> children) => Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: children),
        ),
      );

  /// Ek bill ke items ikatthe. Purani entries (bill_key khali) alag alag rehti hain.
  List<List<Map<String, dynamic>>> _bills(List<Map<String, dynamic>> rows) {
    final groups = <String, List<Map<String, dynamic>>>{};
    for (final r in rows) {
      final key = s(r['bill_key']).isEmpty ? 'id${r['id']}' : s(r['bill_key']);
      groups.putIfAbsent(key, () => []).add(r);
    }
    return groups.values.toList();
  }

  Widget _billCard(List<Map<String, dynamic>> bill, {required bool complete, Map<String, dynamic> bills = const {}}) {
    final billKey = s(bill.first['bill_key']);
    final info = billKey.isEmpty ? <String, dynamic>{} : asMap(bills[billKey]);
    final total = bill.where((r) => r['cancelled'] != true).fold<double>(0, (sum, r) => sum + toD(r['total']) - toD(r['returned_total']));
    return Card(
      child: Column(children: [
        ListTile(
          title: Text(s(bill.first['supplier']), style: const TextStyle(fontWeight: FontWeight.w800)),
          onTap: billKey.isEmpty ? null : () => pushScoped<void>(context, PurchaseBillScreen(billKey: billKey)),
          subtitle: Text([
            dateText(s(bill.first['date'])),
            if (s(bill.first['bill_no']).isNotEmpty) 'Bill # ${s(bill.first['bill_no'])}',
          ].join('  -  ')),
          // Aakhri bill ke kuch items agle page par ho sakte hain: tab adhura total na dikhao.
          trailing: complete || info.isNotEmpty ? Text(rs(info.isEmpty ? total : info['total']), style: const TextStyle(fontWeight: FontWeight.w800)) : null,
        ),
        const Divider(height: 1),
        for (final r in bill)
          ListTile(
            dense: true,
            title: Text(s(r['product']), style: const TextStyle(fontWeight: FontWeight.w700)),
            subtitle: Text('${_qtyText(r['qty'])} x ${rs(r['unit_cost'])} = ${rs(r['total'])}'
                '${toD(r['returned_qty']) > 0 ? '\nReturned ${_qtyText(r['returned_qty'])} (-${rs(r['returned_total'])})' : ''}'),
            trailing: r['cancelled'] == true
                ? const Text('Cancelled', style: TextStyle(color: kMuted))
                : Row(mainAxisSize: MainAxisSize.min, children: [
                    if (toD(r['returned_qty']) <= 0)
                      TextButton(onPressed: _busy ? null : () => _cancel(r), child: const Text('Cancel')),
                  ]),
          ),
        if (info.isNotEmpty) _payment(billKey, info),
      ]),
    );
  }

  double get _itemsTotal => _items.fold<double>(0, (sum, i) => sum + i.total);

  /// Full: list ka total, aur wo line bhi jo bhari hai magar abhi add nahi hui.
  void _payFull() {
    final pending = toD(_qty.text.replaceAll(',', '')) * toD(_cost.text.replaceAll(',', ''));
    _paid.text = _qtyText(((_itemsTotal + pending) * 100).round() / 100);
  }

  Future<void> _addPayment(String billKey, double due) async {
    var text = _qtyText(due);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Add payment'),
        content: TextFormField(
          initialValue: text,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: InputDecoration(labelText: 'Amount (due ${rs(due)})'),
          onChanged: (v) => text = v,
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok != true) return;
    final key = newRequestKey();
    await _run(() async {
      await Api.payPurchase({'bill_key': billKey, 'amount': text.trim().replaceAll(',', ''), 'request_key': key});
      _key.currentState?.reload();
    });
  }

  Future<void> _undoPayment(int id) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Undo last payment?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Yes')),
        ],
      ),
    );
    if (ok != true) return;
    await _run(() async {
      await Api.cancelPurchasePayment(id);
      _key.currentState?.reload();
    });
  }

  Widget _payment(String billKey, Map<String, dynamic> info) {
    final paid = toD(info['paid']);
    final due = ((toD(info['total']) - paid) * 100).round() / 100;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 4, 8, 8),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Paid ${rs(paid)}  -  ${due < 0 ? 'Extra paid ${rs(-due)}' : 'Due ${rs(due)}'}',
            style: const TextStyle(fontWeight: FontWeight.w700)),
        Wrap(children: [
          if (due > 0)
            TextButton(onPressed: _busy ? null : () => _addPayment(billKey, due), child: const Text('Add payment')),
          if (info['last_payment_id'] != null)
            TextButton(
                onPressed: _busy ? null : () => _undoPayment(toI(info['last_payment_id'])),
                child: const Text('Undo last payment')),
        ]),
      ]),
    );
  }

  /// Har supplier ka total baqi (sab bills mila kar).
  Widget _duesCard(List<Map<String, dynamic>> dues) => _card([
        const Text('Supplier balance', style: TextStyle(fontWeight: FontWeight.w800)),
        for (final x in dues)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Row(children: [
              Expanded(child: Text(s(x['supplier']))),
              Text(toD(x['due']) < 0 ? 'Extra paid ${rs(-toD(x['due']))}' : 'Due ${rs(x['due'])}',
                  style: const TextStyle(fontWeight: FontWeight.w700)),
            ]),
          ),
      ]);

  Future<void> _editSupplier(String name, Map<String, dynamic> info) async {
    var phone = s(info['phone']);
    var address = s(info['address']);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(name),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            TextFormField(initialValue: phone, maxLength: 20, keyboardType: TextInputType.phone,
                decoration: const InputDecoration(labelText: 'Phone'), onChanged: (v) => phone = v),
            TextFormField(initialValue: address, maxLength: 200,
                decoration: const InputDecoration(labelText: 'Address'), onChanged: (v) => address = v),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok != true) return;
    await _run(() async {
      await Api.saveSupplier({'name': name, 'phone': phone.trim(), 'address': address.trim()});
      _key.currentState?.reload();
    });
  }

  Widget _supplierDetail(List<Map<String, dynamic>> all) {
    final name = _supplier.text.trim();
    if (name.isEmpty) return const SizedBox.shrink();
    final matches = all.where((x) => s(x['name']).toLowerCase() == name.toLowerCase());
    final info = matches.isEmpty ? <String, dynamic>{} : matches.first;
    final due = _dueOf(name);
    final text = [s(info['phone']), s(info['address'])].where((v) => v.isNotEmpty).join('  -  ');
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (text.isNotEmpty) Text(text, style: const TextStyle(color: kMuted)),
      if (due != 0)
        Text(due > 0 ? 'Pichla baqaya ${rs(due)}' : 'Extra paid ${rs(-due)}',
            style: TextStyle(color: due > 0 ? kBad : kOk, fontWeight: FontWeight.w700))
      else if (matches.isNotEmpty)
        const Text('Koi baqaya nahi', style: TextStyle(color: kOk)),
      TextButton(
        onPressed: _busy ? null : () => _editSupplier(name, info),
        child: Text(text.isEmpty ? 'Add phone / address' : 'Edit supplier'),
      ),
    ]);
  }

  List<Widget> _detailFields(List<String> suppliers, List<Map<String, dynamic>> info) => [
        TextField(controller: _supplier, enabled: !_busy, maxLength: 100,
            onChanged: (_) => setState(() {}),
            decoration: const InputDecoration(labelText: 'Supplier', prefixIcon: Icon(Icons.store_outlined), counterText: '')),
        if (suppliers.isNotEmpty)
          Wrap(spacing: 6, children: [
            for (final n in suppliers.take(6))
              ActionChip(label: Text(n), onPressed: _busy ? null : () => setState(() => _supplier.text = n)),
          ]),
        _supplierDetail(info),
        const SizedBox(height: 8),
        TextField(controller: _billNo, enabled: !_busy, maxLength: 30,
            decoration: const InputDecoration(labelText: 'Bill number (optional)', prefixIcon: Icon(Icons.tag), counterText: '')),
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text('Date: ${dateText(ymdOf(_date))}'),
          trailing: const Icon(Icons.calendar_today_outlined),
          onTap: _busy ? null : _pickDate,
        ),
      ];

  Future<void> _scan(List<Map<String, dynamic>> products) async {
    final code = await Navigator.push<String>(context, MaterialPageRoute(builder: (_) => const BarcodeScanScreen()));
    if (code == null || !mounted) return;
    // Pehle barcode, na mile to serial number.
    var matches = products.where((p) => s(p['barcode']) == code);
    if (matches.isEmpty) matches = products.where((p) => s(p['serial_no']) == code);
    final missing = 'No approved product has barcode or serial $code.';
    setState(() {
      if (matches.isEmpty) {
        _error = missing;
      } else {
        _product = toI(matches.first['id']);
        _error = null;
      }
    });
    if (matches.isEmpty) AppScope.read(context).toast(missing);
  }

  Future<void> _pick(List<Map<String, dynamic>> products) async {
    final id = await pickProduct(context, [
      for (final p in products)
        PickItem(
          id: toI(p['id']),
          name: s(p['name']),
          price: toD(p['price']),
          stock: p['stock'] == null ? null : toD(p['stock']),
          code: '${s(p['serial_no'])} ${s(p['barcode'])}',
        ),
    ]);
    if (id == null || !mounted) return;
    setState(() {
      _product = id;
      if (_qty.text.trim().isEmpty) _qty.text = '1';
      _error = null;
    });
  }

  void _removeItem(int n) {
    final item = _items[n];
    setState(() {
      _items.removeAt(n);
      if (_items.isEmpty) _billKey = newRequestKey();
    });
    final billKey = _billKey;
    showUndo(context, item.name, () {
      if (!mounted || _busy || _items.contains(item)) return;
      setState(() {
        if (_items.isEmpty) _billKey = billKey;
        _items.insert(n > _items.length ? _items.length : n, item);
      });
    });
  }

  /// Item ko wapas neeche wali line mein lao taake badla ja sake.
  void _editItem(int n) {
    if (_product != null || _cost.text.trim().isNotEmpty) {
      AppScope.read(context).toast('Pehle neeche wala item add karein.');
      return;
    }
    final item = _items[n];
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    setState(() {
      _product = item.product;
      _qty.text = item.qty;
      _cost.text = item.cost;
      _sale.text = item.salePrice;
      _items.removeAt(n);
      _error = null;
    });
  }

  /// Mojooda product form kholo. Ye screen peeche zinda rehti hai, is liye bhari hui list nahi mit-ti.
  Future<void> _newProduct() async {
    if (_busy) return;
    final before = Set<int>.of(_productIds);
    final saved = await openProductForm(context);
    if (!saved || !mounted) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    await _key.currentState?.reload();
    if (!mounted) return;
    final added = _productIds.difference(before);
    setState(() {
      _busy = false;
      if (added.length == 1) _product = added.first;
    });
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Product saved'),
        content: Text(added.isEmpty
            ? 'It is not in the purchase list yet. A new product appears here after it is approved. '
                'If it is already approved, pull down to refresh.\n\nYour item list is unchanged.'
            : 'Now enter the quantity and cost price in this purchase.'),
        actions: [FilledButton(onPressed: () => Navigator.pop(ctx), child: const Text('OK'))],
      ),
    );
  }

  List<Widget> _itemFields(List<Map<String, dynamic>> products) {
    final selected = products.any((p) => toI(p['id']) == _product) ? _product : null;
    const number = TextInputType.numberWithOptions(decimal: true);
    return [
      Row(children: [
        Expanded(
          child: OutlinedButton.icon(
            onPressed: _busy ? null : () => _scan(products),
            icon: const Icon(Icons.qr_code_scanner),
            label: const Text('Scan'),
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: OutlinedButton.icon(
            onPressed: _busy ? null : _newProduct,
            icon: const Icon(Icons.add_box_outlined),
            label: const Text('New product'),
          ),
        ),
      ]),
      const SizedBox(height: 10),
      const EntryHeader(price: 'Cost'),
      for (var n = 0; n < _items.length; n++) ...[
        EntryRow(
          product: EntryCell(_items[n].name, onTap: _busy ? null : () => _editItem(n)),
          qty: EntryCell(_qtyText(_items[n].qty), center: true, onTap: _busy ? null : () => _editItem(n)),
          price: EntryCell(_qtyText(_items[n].cost), center: true, onTap: _busy ? null : () => _editItem(n)),
          total: EntryTotal(_items[n].total),
          action: EntryRemove(onPressed: _busy ? null : () => _removeItem(n)),
        ),
        Padding(
          padding: const EdgeInsets.only(left: 4, bottom: 8),
          child: Text('munafa ${rs(_profit(_items[n].product, _items[n].qty, _items[n].cost, _items[n].salePrice))}',
              style: const TextStyle(fontSize: 12, color: kMuted)),
        ),
      ],
      EntryRow(
        product: EntryCell(
            selected == null ? 'Chunein ▾' : s(products.firstWhere((p) => toI(p['id']) == selected)['name']),
            onTap: _busy ? null : () => _pick(products)),
        qty: EntryInput(controller: _qty, enabled: !_busy, onChanged: () => setState(() {})),
        price: EntryInput(controller: _cost, enabled: !_busy, onChanged: () => setState(() {})),
        total: EntryTotal(parseNum(_qty.text) * parseNum(_cost.text)),
      ),
      _rateHint(),
      const SizedBox(height: 10),
      TextField(
        controller: _sale,
        enabled: !_busy,
        keyboardType: number,
        onChanged: (_) => setState(() {}),
        decoration: InputDecoration(labelText: 'Sale price (Rs)', helperText: _saleHint(products)),
      ),
      const SizedBox(height: 10),
      FilledButton.tonalIcon(
        onPressed: _busy ? null : () => _addItem(products),
        icon: const Icon(Icons.add),
        label: const Text('Add row'),
      ),
    ];
  }

  List<Widget> _saveFields(List<Map<String, dynamic>> products) => [
        TotalBox(label: 'Bill total', amount: _itemsTotal, note: '${_items.length} item(s)  -  andaza munafa ${rs(_itemsProfit)}'),
        const SizedBox(height: 8),
        Row(children: [
          Expanded(
            child: OutlinedButton.icon(
              onPressed: _busy ? null : _takePhoto,
              icon: Icon(_photo == null ? Icons.add_a_photo_outlined : Icons.check_circle, color: _photo == null ? null : kOk),
              label: Text(_photo == null ? 'Bill ki photo' : 'Photo lag gayi (badlein)'),
            ),
          ),
          if (_photo != null)
            IconButton(
                tooltip: 'Photo hatayein',
                icon: const Icon(Icons.close),
                onPressed: _busy ? null : () => setState(() => _photo = null)),
        ]),
        const SizedBox(height: 12),
        TextField(controller: _note, enabled: !_busy, maxLength: 200,
            decoration: const InputDecoration(labelText: 'Note (optional)')),
        Row(children: [
          Expanded(
            child: TextField(controller: _paid, enabled: !_busy,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(labelText: 'Paid amount (Rs)')),
          ),
          TextButton(onPressed: _busy ? null : _payFull, child: const Text('Full')),
        ]),
        const SizedBox(height: 8),
        if (_error != null)
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Text(_error!, style: const TextStyle(color: kBad, fontWeight: FontWeight.w700)),
          ),
        FilledButton(
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
          onPressed: _busy ? null : () => _save(products),
          child: _busy
              ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
              : const Text('Save purchase'),
        ),
      ];

  @override
  Widget build(BuildContext context) {
    // Phone terha (landscape) ho to do column.
    final wide = MediaQuery.of(context).size.width >= 600;
    return PopScope(
      canPop: !_busy, // save ke darmiyan screen band na ho
      child: Scaffold(
      appBar: AppBar(title: const Text('Purchases')),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: _load,
        builder: (context, d, reload) {
          final products = listOfMaps(d['products']);
          final rows = [...listOfMaps(d['purchases']), ..._older];
          final hasMore = _olderHasMore ?? d['has_more'] == true;
          final suppliers = (d['suppliers'] as List? ?? const []).map((e) => s(e)).toList();
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              if (_restored) DraftBar(onClear: _busy ? null : _clearDraft),
              if (wide)
                Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Expanded(
                    flex: 2,
                    child: Column(children: [
                      SectionCard(
                          icon: Icons.store_outlined,
                          title: 'Supplier',
                          children: _detailFields(suppliers, listOfMaps(d['supplier_info']))),
                      SectionCard(icon: Icons.payments_outlined, title: 'Payment', children: _saveFields(products)),
                    ]),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    flex: 3,
                    child: SectionCard(
                        icon: Icons.inventory_2_outlined, title: 'Items', children: _itemFields(products)),
                  ),
                ])
              else ...[
                SectionCard(
                    icon: Icons.store_outlined,
                    title: 'Supplier',
                    children: _detailFields(suppliers, listOfMaps(d['supplier_info']))),
                SectionCard(icon: Icons.inventory_2_outlined, title: 'Items', children: _itemFields(products)),
                SectionCard(icon: Icons.payments_outlined, title: 'Payment', children: _saveFields(products)),
              ],
              if (listOfMaps(d['supplier_dues']).isNotEmpty) _duesCard(listOfMaps(d['supplier_dues'])),
              const Padding(
                padding: EdgeInsets.fromLTRB(2, 12, 2, 4),
                child: Text('History', style: TextStyle(fontWeight: FontWeight.w800)),
              ),
              if (rows.isEmpty)
                const EmptyState(icon: Icons.shopping_cart_outlined, title: 'No purchases yet')
              else
                for (final bill in _bills(rows))
                  _billCard(bill,
                      complete: !hasMore || !identical(bill.first, _bills(rows).last.first),
                      bills: {..._olderBills, ...asMap(d['bills'])}),
              if (hasMore) TextButton(onPressed: _busy ? null : _more, child: const Text('Load more')),
            ],
          );
        },
      ),
      ),
    );
  }
}
