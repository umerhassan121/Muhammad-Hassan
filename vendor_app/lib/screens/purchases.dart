import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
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
  _Item(this.product, this.name, this.qty, this.cost);

  final int product;
  final String name;
  final String qty;
  final String cost;
  final String requestKey = newRequestKey();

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
  final TextEditingController _note = TextEditingController();
  final TextEditingController _billNo = TextEditingController();
  final TextEditingController _paid = TextEditingController();
  final TextEditingController _search = TextEditingController();
  final Map<String, dynamic> _olderBills = {};
  final Map<String, String> _returnKeys = {}; // net atke to dobara wapsi na bane
  final List<Map<String, dynamic>> _older = []; // page 2 se aage
  int _page = 1;
  bool? _olderHasMore;
  final List<_Item> _items = [];
  String _billKey = newRequestKey(); // list ke saare items ek bill
  int? _product;
  Set<int> _productIds = {}; // aakhri load ke approved products
  DateTime _date = DateTime.now();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _supplier.dispose();
    _qty.dispose();
    _cost.dispose();
    _note.dispose();
    _billNo.dispose();
    _paid.dispose();
    _search.dispose();
    super.dispose();
  }

  Future<Map<String, dynamic>> _load() async {
    final d = await Api.purchases(1);
    _older.clear();
    _olderBills.clear();
    _page = 1;
    _olderHasMore = null;
    _productIds = listOfMaps(d['products']).map((p) => toI(p['id'])).toSet();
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

  /// Neeche wali line ko list mein daalo. Kuch adhura ho to false.
  bool _addItem(List<Map<String, dynamic>> products) {
    final qty = _qty.text.trim().replaceAll(',', '');
    final cost = _cost.text.trim().replaceAll(',', '');
    final matches = products.where((p) => toI(p['id']) == _product);
    if (matches.isEmpty || toD(qty) <= 0 || toD(cost) <= 0) {
      setState(() => _error = 'Choose a product and enter quantity and unit cost.');
      return false;
    }
    setState(() {
      _items.add(_Item(toI(matches.first['id']), s(matches.first['name']), qty, cost));
      _product = null;
      _qty.clear();
      _cost.clear();
      _error = null;
    });
    return true;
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
      if (paid > 0) {
        try {
          await Api.payPurchase({'bill_key': billKey, 'amount': paidText, 'request_key': newRequestKey()});
        } on ApiException catch (e) {
          if (await st.handleApiError(e)) return;
          if (mounted) {
            setState(() => _error = 'Items saved, but check the payment in History (use Add payment). ${e.message}');
          }
          _key.currentState?.reload();
          return;
        }
      }
      st.toast('$saved item(s) saved, stock updated.');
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

  Future<void> _return(Map<String, dynamic> r) async {
    final left = toD(r['qty']) - toD(r['returned_qty']);
    var text = '';
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Return to supplier'),
        content: TextFormField(
          autofocus: true,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: InputDecoration(
              labelText: 'Qty (max ${_qtyText(left)})', helperText: 'Stock and bill amount will go down. No undo.'),
          onChanged: (v) => text = v,
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Return')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    final qty = text.trim().replaceAll(',', '');
    if (toD(qty) <= 0 || toD(qty) > left + 0.0001) {
      setState(() => _error = 'Return quantity must be between 0 and ${_qtyText(left)}.');
      AppScope.read(context).toast(_error!);
      return;
    }
    // returned_qty key mein hai: kamyab wapsi ke baad agli wapsi ko nayi key milti hai.
    final slot = '${r['id']}:${r['returned_qty']}:$qty';
    final key = _returnKeys.putIfAbsent(slot, newRequestKey);
    final st = AppScope.read(context);
    await _run(() async {
      await Api.returnPurchase(toI(r['id']), {'qty': qty, 'request_key': key});
      _returnKeys.remove(slot);
      st.toast('Returned. Stock updated.');
      _key.currentState?.reload();
    });
    if (mounted && _error != null) st.toast(_error!);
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

  /// Product | Qty | Cost | button: header, items aur nayi line sab ek hi dhaanche mein.
  Widget _line(Widget product, Widget qty, Widget cost, Widget action) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(children: [
          Expanded(child: product),
          const SizedBox(width: 6),
          SizedBox(width: 62, child: qty),
          const SizedBox(width: 6),
          SizedBox(width: 72, child: cost),
          SizedBox(width: 44, child: action),
        ]),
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
                    if (toD(r['qty']) - toD(r['returned_qty']) > 0.0001)
                      TextButton(onPressed: _busy ? null : () => _return(r), child: const Text('Return')),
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
    final text = [s(info['phone']), s(info['address'])].where((v) => v.isNotEmpty).join('  -  ');
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (text.isNotEmpty) Text(text, style: const TextStyle(color: kMuted)),
      TextButton(
        onPressed: _busy ? null : () => _editSupplier(name, info),
        child: Text(text.isEmpty ? 'Add phone / address' : 'Edit supplier'),
      ),
    ]);
  }

  List<Widget> _detailFields(List<String> suppliers, List<Map<String, dynamic>> info) => [
        const Text('New purchase', style: TextStyle(fontWeight: FontWeight.w800)),
        const SizedBox(height: 8),
        TextField(controller: _supplier, enabled: !_busy, maxLength: 100,
            onChanged: (_) => setState(() {}),
            decoration: const InputDecoration(labelText: 'Supplier', counterText: '')),
        if (suppliers.isNotEmpty)
          Wrap(spacing: 6, children: [
            for (final n in suppliers.take(6))
              ActionChip(label: Text(n), onPressed: _busy ? null : () => setState(() => _supplier.text = n)),
          ]),
        _supplierDetail(info),
        const SizedBox(height: 8),
        TextField(controller: _billNo, enabled: !_busy, maxLength: 30,
            decoration: const InputDecoration(labelText: 'Bill number (optional)', counterText: '')),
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
        _search.clear();
        _error = null;
      }
    });
    if (matches.isEmpty) AppScope.read(context).toast(missing);
  }

  /// Naam, serial ya barcode ke kisi hisse se dhoondo.
  List<Widget> _searchFields(List<Map<String, dynamic>> products) {
    final q = _search.text.trim().toLowerCase();
    final found = q.isEmpty
        ? const <Map<String, dynamic>>[]
        : products
            .where((p) => ['name', 'serial_no', 'barcode'].any((k) => s(p[k]).toLowerCase().contains(q)))
            .toList();
    return [
      TextField(
        controller: _search,
        enabled: !_busy,
        onChanged: (_) => setState(() {}),
        decoration: const InputDecoration(labelText: 'Search name or serial', prefixIcon: Icon(Icons.search)),
      ),
      for (final p in found.take(8))
        ListTile(
          dense: true,
          contentPadding: EdgeInsets.zero,
          title: Text(s(p['name'])),
          subtitle: s(p['serial_no']).isEmpty ? null : Text('Serial: ${s(p['serial_no'])}'),
          onTap: _busy
              ? null
              : () {
                  FocusScope.of(context).unfocus();
                  setState(() {
                    _product = toI(p['id']);
                    _search.clear();
                    _error = null;
                  });
                },
        ),
      if (found.length > 8) Text('${found.length - 8} more. Type more to narrow.', style: const TextStyle(color: kMuted)),
      if (q.isNotEmpty && found.isEmpty)
        const Text('No approved product found. Check the name or serial.', style: TextStyle(color: kBad)),
    ];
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
            : 'The stock you entered in the product form is already added. '
                'In this purchase, enter only extra quantity, otherwise stock is counted twice.'),
        actions: [FilledButton(onPressed: () => Navigator.pop(ctx), child: const Text('OK'))],
      ),
    );
  }

  List<Widget> _itemFields(List<Map<String, dynamic>> products) {
    final selected = products.any((p) => toI(p['id']) == _product) ? _product : null;
    const number = TextInputType.numberWithOptions(decimal: true);
    final total = _items.fold<double>(0, (sum, i) => sum + i.total);
    return [
      Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
        const Text('Items', style: TextStyle(fontWeight: FontWeight.w800)),
        TextButton.icon(
          onPressed: _busy ? null : () => _scan(products),
          icon: const Icon(Icons.qr_code_scanner),
          label: const Text('Scan barcode'),
        ),
      ]),
      Align(
        alignment: Alignment.centerLeft,
        child: TextButton.icon(
          onPressed: _busy ? null : _newProduct,
          icon: const Icon(Icons.add_box_outlined),
          label: const Text('New product'),
        ),
      ),
      for (final i in _items)
        _line(
          Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(i.name, style: const TextStyle(fontWeight: FontWeight.w700)),
            Text(rs(i.total), style: const TextStyle(color: kMuted)),
          ]),
          Text(_qtyText(i.qty)),
          Text(rs(i.cost)),
          IconButton(
            tooltip: 'Remove',
            icon: const Icon(Icons.close, color: kBad),
            onPressed: _busy
                ? null
                : () => setState(() {
                      _items.remove(i);
                      if (_items.isEmpty) _billKey = newRequestKey();
                    }),
          ),
        ),
      ..._searchFields(products),
      const SizedBox(height: 6),
      _line(
        DropdownButtonFormField<int>(
          value: selected,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Product'),
          items: [
            for (final p in products)
              DropdownMenuItem(value: toI(p['id']), child: Text(s(p['name']), overflow: TextOverflow.ellipsis)),
          ],
          onChanged: _busy ? null : (v) => setState(() => _product = v),
        ),
        TextField(controller: _qty, enabled: !_busy, keyboardType: number,
            decoration: const InputDecoration(labelText: 'Qty')),
        TextField(controller: _cost, enabled: !_busy, keyboardType: number,
            decoration: const InputDecoration(labelText: 'Cost')),
        IconButton.filled(
          tooltip: 'Add item',
          icon: const Icon(Icons.add),
          onPressed: _busy ? null : () => _addItem(products),
        ),
      ),
      if (_items.isNotEmpty) ...[
        const Divider(),
        Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          const Text('Total', style: TextStyle(fontWeight: FontWeight.w800)),
          Text(rs(total), style: const TextStyle(fontWeight: FontWeight.w800)),
        ]),
      ],
    ];
  }

  List<Widget> _saveFields(List<Map<String, dynamic>> products) => [
        const SizedBox(height: 8),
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
              if (wide)
                Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Expanded(flex: 2, child: _card([..._detailFields(suppliers, listOfMaps(d['supplier_info'])), ..._saveFields(products)])),
                  const SizedBox(width: 8),
                  Expanded(flex: 3, child: _card(_itemFields(products))),
                ])
              else
                _card([
                  ..._detailFields(suppliers, listOfMaps(d['supplier_info'])),
                  ..._itemFields(products),
                  ..._saveFields(products),
                ]),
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
