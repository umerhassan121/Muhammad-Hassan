import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../services/api.dart';
import '../utils.dart';
import 'new_sale.dart' show newUuid;

const _reasons = ['Damaged', 'Expired', 'Wrong item', 'Not needed', 'Other'];

String _noteText(Map<String, dynamic> n) => [
      'Return Note ${n['no']} - ${dateTimeText('${n['date']}')}',
      'Against: ${n['ref']}',
      for (final l in listOfMaps(n['lines'])) '${l['name']}: ${numText(l['qty'])} = ${rs(l['amount'])}',
      'Total: ${rs(n['total'])}',
      if (toD(n['credit']) > 0) 'Adjusted in udhaar: ${rs(n['credit'])}',
      if (s(n['method']).isNotEmpty && toD(n['total']) > toD(n['credit']))
        'Refunded (${n['method']}): ${rs(toD(n['total']) - toD(n['credit']))}',
      'Reason: ${n['reason']}',
    ].join('\n');

class ReturnsScreen extends StatelessWidget {
  /// Staff ko sirf sale return.
  final bool purchases;
  const ReturnsScreen({super.key, this.purchases = true});

  @override
  Widget build(BuildContext context) => DefaultTabController(
        length: purchases ? 2 : 1,
        child: Scaffold(
          appBar: AppBar(
            title: const Text('Returns'),
            bottom: TabBar(tabs: [const Tab(text: 'Sale Return'), if (purchases) const Tab(text: 'Purchase Return')]),
          ),
          body: TabBarView(children: [const _ReturnTab(sale: true), if (purchases) const _ReturnTab(sale: false)]),
        ),
      );
}

class _ReturnTab extends StatefulWidget {
  final bool sale;
  const _ReturnTab({required this.sale});

  @override
  State<_ReturnTab> createState() => _ReturnTabState();
}

class _ReturnTabState extends State<_ReturnTab> {
  final _search = TextEditingController();
  List<Map<String, dynamic>> _bills = [], _history = [];
  bool _busy = true;
  String _error = '';
  int _no = 0;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final no = ++_no;
    setState(() {
      _busy = true;
      _error = '';
    });
    try {
      final d = await Api.returnsList(widget.sale, _search.text.trim());
      if (!mounted || no != _no) return;
      _bills = listOfMaps(d['bills']);
      _history = listOfMaps(d['history']);
    } on ApiException catch (e) {
      if (no == _no) _error = e.message;
    }
    if (mounted && no == _no) setState(() => _busy = false);
  }

  Future<void> _open(Map<String, dynamic> bill) async {
    await Navigator.push<void>(
        context, MaterialPageRoute(builder: (_) => _ReturnBill(sale: widget.sale, bill: bill)));
    if (mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final open = _bills.where((b) => listOfMaps(b['lines']).any((l) => toD(l['left']) > 0)).toList();
    return ListView(padding: const EdgeInsets.all(12), children: [
      TextField(
        controller: _search,
        textInputAction: TextInputAction.search,
        onSubmitted: (_) => _load(),
        decoration: InputDecoration(
            labelText: widget.sale ? 'Sale no, product or customer' : 'Supplier, bill no or product',
            prefixIcon: const Icon(Icons.search),
            border: const OutlineInputBorder()),
      ),
      if (_busy) const LinearProgressIndicator(),
      if (_error.isNotEmpty)
        ListTile(title: Text(_error), trailing: TextButton(onPressed: _load, child: const Text('Retry'))),
      for (final b in open)
        Card(
          child: ListTile(
            title: Text(s(b['title']), style: const TextStyle(fontWeight: FontWeight.w700)),
            subtitle: Text('${dateText(s(b['date']).split('T').first)} - ${b['party']}\n'
                '${listOfMaps(b['lines']).map((l) => l['name']).join(', ')}',
                maxLines: 3, overflow: TextOverflow.ellipsis),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => _open(b),
          ),
        ),
      if (!_busy && _error.isEmpty && open.isEmpty)
        const Padding(padding: EdgeInsets.all(16), child: Text('Nothing found to return.')),
      if (_history.isNotEmpty) ...[
        const Padding(
            padding: EdgeInsets.only(top: 16),
            child: Text('Recent returns', style: TextStyle(fontWeight: FontWeight.w800))),
        for (final n in _history)
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: Text('${n['no']} - ${rs(n['total'])}'),
            subtitle: Text('${n['ref']} - ${n['reason']}'),
            trailing: const Icon(Icons.share),
            onTap: () => Share.share(_noteText(n)),
          ),
      ],
    ]);
  }
}

class _ReturnBill extends StatefulWidget {
  final bool sale;
  final Map<String, dynamic> bill;
  const _ReturnBill({required this.sale, required this.bill});

  @override
  State<_ReturnBill> createState() => _ReturnBillState();
}

class _ReturnBillState extends State<_ReturnBill> {
  final Map<int, double> _qty = {};
  String? _reason;
  String _method = 'cash';
  bool _busy = false;

  /// Jawab na aaye to wohi request dobara jati hai (double return nahi banta).
  Map<String, dynamic>? _pending;

  late final _lines = listOfMaps(widget.bill['lines']);
  double get _total => _lines.fold(0, (t, l) => t + (_qty[toI(l['id'])] ?? 0) * toD(l['rate']));

  void _set(Map<String, dynamic> l, double v) => setState(() {
        final q = v.clamp(0, toD(l['left'])).toDouble();
        if (q <= 0) {
          _qty.remove(toI(l['id']));
        } else {
          _qty[toI(l['id'])] = q;
        }
      });

  Future<void> _type(Map<String, dynamic> l) async {
    var text = '';
    final v = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(s(l['name'])),
        content: TextField(
            autofocus: true,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: InputDecoration(labelText: 'Return qty (max ${numText(l['left'])})'),
            onChanged: (x) => text = x),
        actions: [TextButton(onPressed: () => Navigator.pop(ctx, text), child: const Text('OK'))],
      ),
    );
    final q = double.tryParse(v?.trim() ?? '');
    if (q != null && mounted) _set(l, q);
  }

  Future<void> _save() async {
    if (_busy) return;
    final messenger = ScaffoldMessenger.of(context);
    if (_pending == null) {
      if (_reason == null) {
        messenger.showSnackBar(const SnackBar(content: Text('Select a return reason.')));
        return;
      }
      final yes = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Confirm return'),
          content: Text('Amount: ${rs(double.parse(_total.toStringAsFixed(2)))}\n'
              'Stock will ${widget.sale ? 'increase' : 'decrease'}. This cannot be undone.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Back')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Confirm')),
          ],
        ),
      );
      if (yes != true || !mounted) return;
      final key = newUuid();
      _pending = {
        'items': [for (final e in _qty.entries) {'item_id': e.key, 'qty': e.value}],
        'reason': _reason,
        if (widget.sale) ...{'sale_id': widget.bill['id'], 'client_uuid': key, 'method': _method},
        if (!widget.sale) 'request_key': key,
      };
    }
    setState(() => _busy = true);
    try {
      final d = await Api.saveReturn(widget.sale, _pending!);
      if (!mounted) return;
      _pending = null;
      final note = Map<String, dynamic>.from(d['note'] as Map);
      await showDialog<void>(
        context: context,
        barrierDismissible: false,
        builder: (ctx) => AlertDialog(
          title: Text('Return ${note['no']} saved'),
          content: SingleChildScrollView(child: Text(_noteText(note))),
          actions: [
            TextButton(onPressed: () => Share.share(_noteText(note)), child: const Text('Share')),
            FilledButton(onPressed: () => Navigator.pop(ctx), child: const Text('Done')),
          ],
        ),
      );
      if (mounted) Navigator.pop(context);
    } on ApiException catch (e) {
      final unsure = e.status == 0 || e.status >= 500 || e.code == 'network';
      if (!unsure) _pending = null;
      if (mounted) setState(() => _busy = false);
      messenger.showSnackBar(SnackBar(content: Text(unsure ? '${e.message} Tap Retry.' : e.message)));
    }
  }

  @override
  Widget build(BuildContext context) {
    final locked = _busy || _pending != null;
    return PopScope(
      canPop: !_busy,
      child: Scaffold(
        appBar: AppBar(title: Text(s(widget.bill['title']))),
        body: AbsorbPointer(
          absorbing: locked,
          child: ListView(padding: const EdgeInsets.all(12), children: [
            Align(
              alignment: Alignment.centerRight,
              child: TextButton(
                  onPressed: () {
                    for (final l in _lines) {
                      _set(l, toD(l['left']));
                    }
                  },
                  child: const Text('Return all')),
            ),
            for (final l in _lines)
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(s(l['name'])),
                subtitle: Text('Bought ${numText(l['qty'])}, can return ${numText(l['left'])}'),
                onTap: toD(l['left']) > 0 ? () => _type(l) : null,
                trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                  IconButton(
                      icon: const Icon(Icons.remove_circle_outline),
                      onPressed: () => _set(l, (_qty[toI(l['id'])] ?? 0) - 1)),
                  Text(numText(_qty[toI(l['id'])] ?? 0), style: const TextStyle(fontWeight: FontWeight.w800)),
                  IconButton(
                      icon: const Icon(Icons.add_circle_outline),
                      onPressed: () => _set(l, (_qty[toI(l['id'])] ?? 0) + 1)),
                ]),
              ),
            const Divider(),
            const Text('Reason', style: TextStyle(fontWeight: FontWeight.w800)),
            Wrap(spacing: 8, children: [
              for (final r in _reasons)
                ChoiceChip(label: Text(r), selected: _reason == r, onSelected: (_) => setState(() => _reason = r)),
            ]),
            if (widget.sale) ...[
              const SizedBox(height: 12),
              const Text('Refund by', style: TextStyle(fontWeight: FontWeight.w800)),
              const SizedBox(height: 6),
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'cash', label: Text('Cash')),
                  ButtonSegment(value: 'online', label: Text('Online')),
                ],
                selected: {_method},
                onSelectionChanged: (v) => setState(() => _method = v.first),
              ),
              if (widget.bill['udhaar'] == true)
                const Padding(
                    padding: EdgeInsets.only(top: 6),
                    child: Text('Udhaar sale: the amount is first taken off the customer balance.')),
            ],
          ]),
        ),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: FilledButton(
              onPressed: _busy || _qty.isEmpty ? null : _save,
              child: Text(_busy
                  ? 'Saving...'
                  : '${_pending != null ? 'Retry' : 'Save Return'} - ${rs(double.parse(_total.toStringAsFixed(2)))}'),
            ),
          ),
        ),
      ),
    );
  }
}
