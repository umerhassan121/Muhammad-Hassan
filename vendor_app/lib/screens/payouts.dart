import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Web Step 8 (V-C): Payouts - apni raqam nikalwane ki request. PAISE ka hisaab sirf server par; app sirf dikhati aur request bhejti hai.
/// Account badalne par password dobara poochta hai. Request / cancel par dobara-dabana (double-tap) se paise do dafa nahi nikalte
/// (har request ki apni key; server bhi ek waqt mein sirf ek pending request manta hai).
Future<void> openPayoutsScreen(BuildContext context) => pushScoped<void>(context, const PayoutsScreen());

class PayoutsScreen extends StatefulWidget {
  const PayoutsScreen({super.key});

  @override
  State<PayoutsScreen> createState() => _PayoutsScreenState();
}

class _PayoutsScreenState extends State<PayoutsScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  Map<String, dynamic>? _last;
  final TextEditingController _amount = TextEditingController();
  final TextEditingController _note = TextEditingController();
  String _reqKey = newRequestKey(); // ek request ki ek key; kamyab hone par nayi
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _amount.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _post(Map<String, dynamic> body, {bool request = false}) async {
    if (_busy) return;
    final st = AppScope.read(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await Api.payoutAction(body);
      st.toast(s(r['message']));
      if (request) {
        _amount.clear();
        _note.clear();
        _reqKey = newRequestKey();
      }
      _key.currentState?.reload();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      if (mounted) setState(() => _error = e.message);
      _key.currentState?.reload();
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _request(Map<String, dynamic> w) async {
    final amt = _amount.text.trim();
    if (toD(amt.replaceAll(',', '')) <= 0) {
      setState(() => _error = 'Enter a valid amount.');
      return;
    }
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Send request?'),
        content: Text('A request to withdraw Rs $amt will be sent to the admin. Only one request can be active at a time.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Send')),
        ],
      ),
    );
    if (ok != true) return;
    await _post({'action': 'request', 'amount': amt, 'note': _note.text.trim(), 'request_key': _reqKey}, request: true);
  }

  Future<void> _cancel(Map<String, dynamic> r) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Cancel request?'),
        content: Text('The request for ${rs(r['amount'])} will be withdrawn.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Yes')),
        ],
      ),
    );
    if (ok == true) await _post({'action': 'cancel', 'request_id': toI(r['id'])});
  }

  Future<void> _editAccount() async {
    final d = _last;
    if (d == null) return;
    final acc = asMap(d['account']);
    final methods = listOfMaps(d['methods']);
    var method = s(acc['method']).isEmpty ? (methods.isNotEmpty ? s(methods.first['key']) : 'bank') : s(acc['method']);
    final title = TextEditingController(text: s(acc['title']));
    final number = TextEditingController(text: s(acc['number']));
    final pass = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setD) => AlertDialog(
          title: const Text('Payout account'),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              DropdownButtonFormField<String>(
                value: method,
                decoration: const InputDecoration(labelText: 'Method'),
                items: [for (final m in methods) DropdownMenuItem(value: s(m['key']), child: Text(s(m['label'])))],
                onChanged: (v) => setD(() => method = v ?? method),
              ),
              TextField(controller: title, decoration: const InputDecoration(labelText: 'Account holder full name')),
              TextField(controller: number, decoration: InputDecoration(labelText: method == 'bank' ? 'Account / IBAN number' : 'Mobile number')),
              TextField(controller: pass, obscureText: true, decoration: const InputDecoration(labelText: 'Your password (required)')),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (ok == true) {
      await _post({
        'action': 'save_account',
        'method': method,
        'account_title': title.text.trim(),
        'account_no': number.text.trim(),
        'password': pass.text,
      });
    }
    title.dispose();
    number.dispose();
    pass.dispose();
  }

  Color _statusColor(String st) => switch (st) { 'paid' => kOk, 'pending' => kWarn, 'rejected' => kBad, _ => kMuted };

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Payouts')),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: () async => _last = await Api.payouts(),
        builder: (context, d, reload) {
          final w = asMap(d['wallet']);
          final acc = asMap(d['account']);
          final reqs = listOfMaps(d['requests']);
          final hasPending = reqs.any((r) => s(r['status']) == 'pending');
          final isSet = acc['is_set'] == true;
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    const Text('Available to withdraw', style: TextStyle(color: kMuted)),
                    Text(rs(w['available']), style: const TextStyle(fontSize: 32, fontWeight: FontWeight.w900, color: kOk)),
                    const Divider(),
                    _kv('Total balance', rs(w['balance'])),
                    if (toD(w['held_recent']) > 0) _kv('Held for recent orders (${toI(w['hold_days'])} days)', rs(w['held_recent'])),
                    if (toD(w['held_cash']) > 0) _kv('Held for cash', rs(w['held_cash'])),
                    if (toD(w['pending']) > 0) _kv('Pending request', rs(w['pending'])),
                    _kv('Minimum request', rs(w['min_amount'])),
                  ]),
                ),
              ),
              Card(
                child: ListTile(
                  leading: const Icon(Icons.account_balance_wallet_outlined),
                  title: Text(isSet ? '${s(acc['title'])}' : 'Payout account not set'),
                  subtitle: Text(isSet ? '${s(acc['method']).toUpperCase()}  ${s(acc['number'])}' : 'Add your account first, then send a request.'),
                  trailing: TextButton(onPressed: _busy ? null : _editAccount, child: Text(isSet ? 'Change' : 'Set up')),
                ),
              ),
              if (_error != null)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 6),
                  child: Text(_error!, style: const TextStyle(color: kBad, fontWeight: FontWeight.w700)),
                ),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    const Text('New request', style: TextStyle(fontWeight: FontWeight.w800)),
                    if (hasPending)
                      const Padding(
                        padding: EdgeInsets.only(top: 6),
                        child: Text('A request is already pending. Wait for it to be processed or cancel it.',
                            style: TextStyle(color: kWarn, fontSize: 13)),
                      )
                    else ...[
                      TextField(
                        controller: _amount,
                        enabled: !_busy && isSet,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Amount (Rs)'),
                      ),
                      TextField(controller: _note, enabled: !_busy && isSet, maxLength: 200, decoration: const InputDecoration(labelText: 'Message (optional)')),
                      const SizedBox(height: 6),
                      FilledButton(
                        onPressed: (_busy || !isSet) ? null : () => _request(w),
                        child: _busy
                            ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                            : const Text('Send request'),
                      ),
                    ],
                  ]),
                ),
              ),
              const Padding(
                padding: EdgeInsets.fromLTRB(2, 12, 2, 4),
                child: Text('Request history', style: TextStyle(fontWeight: FontWeight.w800)),
              ),
              if (reqs.isEmpty)
                const EmptyState(icon: Icons.account_balance_outlined, title: 'No requests yet')
              else
                for (final r in reqs)
                  Card(
                    child: ListTile(
                      title: Text(rs(r['amount']), style: const TextStyle(fontWeight: FontWeight.w800)),
                      subtitle: Text('${dateTimeText(s(r['requested_at']))}  -  ${s(r['method_label'])}'
                          '${s(r['reject_reason']).isNotEmpty ? '\nReason: ${s(r['reject_reason'])}' : ''}'),
                      isThreeLine: s(r['reject_reason']).isNotEmpty,
                      trailing: s(r['status']) == 'pending'
                          ? TextButton(onPressed: _busy ? null : () => _cancel(r), child: const Text('Cancel'))
                          : Text(s(r['status_label']), style: TextStyle(color: _statusColor(s(r['status'])), fontWeight: FontWeight.w800)),
                    ),
                  ),
            ],
          );
        },
      ),
    );
  }

  Widget _kv(String k, String v) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(children: [Expanded(child: Text(k)), Text(v, style: const TextStyle(fontWeight: FontWeight.w700))]),
      );
}
