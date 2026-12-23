import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../services/api.dart';
import '../utils.dart';
import 'new_sale.dart' show newUuid;

String receiptText(Map<String, dynamic> x) => [
      'Sale #${x['sale_no']} - ${dateTimeText('${x['created_at']}')}',
      for (final i in (x['items'] as List)) '${i['name']}: ${numText(i['qty'])} x ${rs(i['price'])} = ${rs(i['total'])}',
      if (toD(x['discount']) > 0) 'Discount: ${rs(x['discount'])}',
      'Total: ${rs(x['total'])}',
      'Payment: ${x['payment_method']} (wasool ${rs(x['paid'])})',
    ].join('\n');

class CounterHistoryScreen extends StatefulWidget {
  const CounterHistoryScreen({super.key});

  @override
  State<CounterHistoryScreen> createState() => _CounterHistoryScreenState();
}

class _CounterHistoryScreenState extends State<CounterHistoryScreen> {
  final List<Map<String, dynamic>> _sales = [];
  int _page = 0;
  bool _more = true;
  bool _busy = false;
  String _error = '';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load({bool reset = false}) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      final d = await Api.counterSales(reset ? 1 : _page + 1);
      if (!mounted) return;
      if (reset) _sales.clear();
      _page = toI(d['page']);
      _more = d['has_more'] == true;
      _sales.addAll(listOfMaps(d['sales']));
      _error = '';
    } on ApiException catch (e) {
      _error = e.message;
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _cancel(Map<String, dynamic> x) async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Sale #${x['sale_no']} cancel karein?'),
        content: const Text('Maal stock mein wapas aa jayega.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Nahi')),
          TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Haan, cancel')),
        ],
      ),
    );
    if (yes != true) return;
    try {
      await Api.counterCancel(toI(x['id']));
      await _load(reset: true);
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Counter sales')),
      body: ListView(children: [
        for (final x in _sales)
          ListTile(
            title: Text('#${x['sale_no']} · ${rs(x['total'])}${x['cancelled'] == true ? ' (cancelled)' : ''}'),
            subtitle: Text('${dateTimeText('${x['created_at']}')} · ${x['payment_method']}'),
            onTap: () => Share.share(receiptText(x)),
            trailing: x['cancelled'] == true
                ? null
                : IconButton(icon: const Icon(Icons.undo), tooltip: 'Cancel', onPressed: () => _cancel(x)),
          ),
        if (_error.isNotEmpty) Padding(padding: const EdgeInsets.all(16), child: Text(_error)),
        if (_busy)
          const Center(child: Padding(padding: EdgeInsets.all(16), child: CircularProgressIndicator()))
        else if (_more || _error.isNotEmpty)
          TextButton(onPressed: _load, child: const Text('Aur dikhayein'))
        else if (_sales.isEmpty)
          const Padding(padding: EdgeInsets.all(16), child: Text('Abhi koi counter sale nahi.')),
      ]),
    );
  }
}

/// Udhaar khata. [pick] true ho to customer chun kar wapas.
class CounterCustomersScreen extends StatefulWidget {
  final bool pick;
  const CounterCustomersScreen({super.key, this.pick = false});

  @override
  State<CounterCustomersScreen> createState() => _CounterCustomersScreenState();
}

class _CounterCustomersScreenState extends State<CounterCustomersScreen> {
  List<Map<String, dynamic>> _list = [];
  String _q = '';

  @override
  void initState() {
    super.initState();
    _load();
  }

  void _snack(String t) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(t)));

  Future<void> _load() async {
    try {
      final d = await Api.counterCustomers(_q);
      if (mounted) setState(() => _list = listOfMaps(d['customers']));
    } on ApiException catch (e) {
      if (mounted) _snack(e.message);
    }
  }

  Future<List<String>?> _ask(String title, List<String> labels, {TextInputType? type}) {
    final values = List<String>.filled(labels.length, '');
    return showDialog<List<String>>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          for (var i = 0; i < labels.length; i++)
            TextField(
                keyboardType: type,
                decoration: InputDecoration(labelText: labels[i]),
                onChanged: (v) => values[i] = v.trim()),
        ]),
        actions: [TextButton(onPressed: () => Navigator.pop(ctx, values), child: const Text('Save'))],
      ),
    );
  }

  Future<void> _addCustomer() async {
    final v = await _ask('Naya customer', ['Naam', 'Phone (optional)']);
    if (v == null || v[0].isEmpty) return;
    try {
      await Api.counterAddCustomer(v[0], v[1]);
      await _load();
    } on ApiException catch (e) {
      if (mounted) _snack(e.message);
    }
  }

  Future<void> _pay(Map<String, dynamic> c) async {
    if (toD(c['balance']) <= 0) return;
    final v = await _ask('${c['name']} se wasooli', ['Raqam'], type: TextInputType.number);
    if (v == null || v[0].isEmpty) return;
    try {
      await Api.counterPay(toI(c['id']), v[0], newUuid());
    } on ApiException catch (e) {
      if (mounted) _snack('${e.message} Dobara daalne se pehle baqaya check karein.');
    }
    if (mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.pick ? 'Customer chunein' : 'Udhaar khata')),
      floatingActionButton: FloatingActionButton(onPressed: _addCustomer, child: const Icon(Icons.person_add)),
      body: ListView(children: [
        Padding(
          padding: const EdgeInsets.all(12),
          child: TextField(
            textInputAction: TextInputAction.search,
            decoration: const InputDecoration(labelText: 'Naam ya phone', border: OutlineInputBorder()),
            onSubmitted: (v) {
              _q = v;
              _load();
            },
          ),
        ),
        for (final c in _list)
          ListTile(
            title: Text('${c['name']}'),
            subtitle: Text('${c['phone']}'),
            trailing: Text('Baqaya ${rs(c['balance'])}'),
            onTap: () => widget.pick ? Navigator.pop(context, c) : _pay(c),
          ),
      ]),
    );
  }
}
