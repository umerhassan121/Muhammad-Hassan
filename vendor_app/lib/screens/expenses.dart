import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Expenses (sirf owner): kiraya, bijli waghera. Profit report isi ko ghatati hai.
/// Har naye form ki apni request_key: net atakne par dobara Save dabane se do entry nahi banti.
Future<void> openExpensesScreen(BuildContext context) => pushScoped<void>(context, const ExpensesScreen());

class ExpensesScreen extends StatefulWidget {
  const ExpensesScreen({super.key});

  @override
  State<ExpensesScreen> createState() => _ExpensesScreenState();
}

class _ExpensesScreenState extends State<ExpensesScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  final TextEditingController _amount = TextEditingController();
  final TextEditingController _note = TextEditingController();
  final List<Map<String, dynamic>> _older = []; // page 2 se aage
  int _page = 1;
  bool? _olderHasMore;
  String? _category;
  DateTime _date = DateTime.now();
  String _reqKey = newRequestKey();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _amount.dispose();
    _note.dispose();
    super.dispose();
  }

  /// Form badla to yeh naya kaam hai: nayi key.
  void _changed([String? _]) => _reqKey = newRequestKey();

  Future<Map<String, dynamic>> _load() async {
    final d = await Api.expenses(1);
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
    final amount = _amount.text.trim().replaceAll(',', '');
    if (_category == null || toD(amount) <= 0) {
      setState(() => _error = 'Choose a category and enter the amount.');
      return;
    }
    if (_category == 'other' && _note.text.trim().isEmpty) {
      setState(() => _error = 'Write in the note what this expense is for.');
      return;
    }
    final st = AppScope.read(context);
    await _run(() async {
      await Api.addExpense({
        'category': _category,
        'amount': amount,
        'expense_date': ymdOf(_date),
        'note': _note.text.trim(),
        'request_key': _reqKey,
      });
      _amount.clear();
      _note.clear();
      _reqKey = newRequestKey();
      st.toast('Expense saved.');
      _key.currentState?.reload();
    });
  }

  Future<void> _cancel(Map<String, dynamic> r) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Cancel expense?'),
        content: Text('${s(r['category_label'])}: ${rs(r['amount'])}'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Yes')),
        ],
      ),
    );
    if (ok != true) return;
    await _run(() async {
      await Api.cancelExpense(toI(r['id']));
      _key.currentState?.reload();
    });
  }

  Future<void> _more() => _run(() async {
        final d = await Api.expenses(_page + 1);
        if (!mounted) return;
        setState(() {
          _page += 1;
          _older.addAll(listOfMaps(d['expenses']));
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

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Expenses')),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: _load,
        builder: (context, d, reload) {
          final categories = listOfMaps(d['categories']);
          final rows = [...listOfMaps(d['expenses']), ..._older];
          final hasMore = _olderHasMore ?? d['has_more'] == true;
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              Card(
                child: ListTile(
                  title: const Text('This month'),
                  trailing: Text(rs(d['month_total']), style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w900)),
                ),
              ),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    const Text('New expense', style: TextStyle(fontWeight: FontWeight.w800)),
                    DropdownButtonFormField<String>(
                      value: _category,
                      isExpanded: true,
                      decoration: const InputDecoration(labelText: 'Category'),
                      items: [
                        for (final c in categories) DropdownMenuItem(value: s(c['code']), child: Text(s(c['label']))),
                      ],
                      onChanged: _busy
                          ? null
                          : (v) => setState(() {
                                _category = v;
                                _changed();
                              }),
                    ),
                    TextField(controller: _amount, enabled: !_busy, onChanged: _changed,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Amount (Rs)')),
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text('Date: ${dateText(ymdOf(_date))}'),
                      trailing: const Icon(Icons.calendar_today_outlined),
                      onTap: _busy ? null : _pickDate,
                    ),
                    TextField(controller: _note, enabled: !_busy, maxLength: 200, onChanged: _changed,
                        decoration: const InputDecoration(labelText: 'Note')),
                    if (_error != null)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 6),
                        child: Text(_error!, style: const TextStyle(color: kBad, fontWeight: FontWeight.w700)),
                      ),
                    FilledButton(
                      onPressed: _busy ? null : _save,
                      child: _busy
                          ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                          : const Text('Save expense'),
                    ),
                  ]),
                ),
              ),
              const Padding(
                padding: EdgeInsets.fromLTRB(2, 12, 2, 4),
                child: Text('History', style: TextStyle(fontWeight: FontWeight.w800)),
              ),
              if (rows.isEmpty)
                const EmptyState(icon: Icons.receipt_outlined, title: 'No expenses yet')
              else
                for (final r in rows)
                  Card(
                    child: ListTile(
                      title: Text('${s(r['category_label'])}  -  ${rs(r['amount'])}',
                          style: const TextStyle(fontWeight: FontWeight.w800)),
                      subtitle: Text('${dateText(s(r['date']))}${s(r['note']).isEmpty ? '' : '\n${s(r['note'])}'}'),
                      isThreeLine: s(r['note']).isNotEmpty,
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
