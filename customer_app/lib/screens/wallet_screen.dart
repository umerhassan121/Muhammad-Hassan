import 'package:flutter/material.dart';

import '../services/api.dart';
import '../theme.dart';
import '../l10n/strings.dart';

class WalletScreen extends StatefulWidget {
  const WalletScreen({super.key});
  @override
  State<WalletScreen> createState() => _WalletScreenState();
}

class _WalletScreenState extends State<WalletScreen> {
  Map<String, dynamic>? _w;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _send();
  }

  Future<void> _send([Map<String, dynamic>? action]) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final w = await Api.wallet(action == null
          ? null
          : {...action, 'key': DateTime.now().microsecondsSinceEpoch.toString()});
      if (mounted) setState(() => _w = w);
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// fields: {server key: label}. Khali fields = sirf confirm.
  Future<void> _ask(String title, String action, [Map<String, String> fields = const {}]) async {
    final ctl = {for (final k in fields.keys) k: TextEditingController()};
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text(title),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            if (action == 'topup' || action == 'gift') Text('Send the payment first:\n${_w?['payment']}'),
            for (final f in fields.entries)
              TextField(controller: ctl[f.key], decoration: InputDecoration(labelText: f.value)),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: Text(trx('No'))),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: Text(trx('OK'))),
        ],
      ),
    );
    if (ok == true && mounted) {
      await _send({'action': action, for (final e in ctl.entries) e.key: e.value.text.trim()});
    }
  }

  Widget _button(String label, VoidCallback onTap) => Padding(
        padding: const EdgeInsets.only(top: 8),
        child: FilledButton(onPressed: _busy ? null : onTap, child: Text(label)),
      );

  @override
  Widget build(BuildContext context) {
    final w = _w;
    const pay = {'amount': 'Amount', 'method': 'JazzCash or Easypaisa', 'reference': 'Transaction ID'};
    return Scaffold(
      appBar: AppBar(title: const Text('Wallet and Pro')),
      body: RefreshIndicator(
        onRefresh: _send,
        child: ListView(padding: const EdgeInsets.all(16), children: [
          if (_busy) const LinearProgressIndicator(),
          if (_error != null) ...[Text(_error!, style: const TextStyle(color: kDanger)), _button('Try again', _send)],
          if (w != null) ...[
            if (w['wallet_on'] == true)
              Text(trx('Balance: Rs. {0}', [w['balance']]), style: Theme.of(context).textTheme.headlineSmall),
            if ('${w['referral']}'.isNotEmpty)
              SelectableText('Your referral code: ${w['referral']} (share it with a friend)'),
            if (w['funds_on'] == true) ...[
              _button('Top-up request', () => _ask('Top-up', 'topup', pay)),
              _button('Buy gift card',
                  () => _ask('Gift card', 'gift', {...pay, 'recipient_name': 'Recipient\'s name'})),
              _button('Redeem gift card', () => _ask('Redeem', 'redeem', {'code': 'Code'})),
            ],
            if (w['points'] != null)
              _button('Convert ${w['points']} points to wallet credit', () => _ask('Convert all points?', 'points')),
            if (w['pro_on'] == true) ...[
              const Divider(height: 32),
              Text(w['pro_active'] == true
                  ? 'Pro is active' : 'Pro: Rs. ${w['pro_price']} / ${w['pro_days']} days'),
              if (w['pro_active'] != true) ...[
                _button('Get Pro with wallet', () => _ask('The amount will be deducted from your wallet. OK?', 'pro_buy')),
                if (w['pro_pending'] == true)
                  const Text('Pro request already sent.')
                else
                  _button('Send Pro request', () => _ask('Send request?', 'pro_request')),
              ],
            ],
            const Divider(height: 32),
            for (final r in [...(w['requests'] as List), ...(w['cards'] as List)]) SelectableText('$r'),
            for (final t in (w['history'] as List))
              ListTile(dense: true, title: Text('${t['text']}'), trailing: Text('${t['amount']}')),
          ],
        ]),
      ),
    );
  }
}
