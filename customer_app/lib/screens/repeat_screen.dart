import 'package:flutter/material.dart';

import '../services/api.dart';
import 'order_detail.dart';
import '../l10n/strings.dart';

class RepeatScreen extends StatefulWidget {
  const RepeatScreen({super.key});
  @override
  State<RepeatScreen> createState() => _RepeatScreenState();
}

class _RepeatScreenState extends State<RepeatScreen> {
  List<Map<String, dynamic>>? _plans;
  String? _error;

  @override
  void initState() {
    super.initState();
    _send();
  }

  Future<void> _send([Map<String, dynamic>? action]) async {
    try {
      final p = await Api.repeatPlans(action);
      if (mounted) {
        setState(() {
          _plans = p;
          _error = null;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    }
  }

  @override
  Widget build(BuildContext context) {
    final plans = _plans;
    return Scaffold(
      appBar: AppBar(title: Text(trx('Repeat orders'))),
      body: RefreshIndicator(
        onRefresh: _send,
        child: ListView(children: [
          if (_error != null) ListTile(title: Text(_error!), trailing: const Icon(Icons.refresh), onTap: _send),
          if (plans == null && _error == null) const LinearProgressIndicator(),
          if (plans != null && plans.isEmpty)
            const ListTile(title: Text('No repeat orders yet. Create one from an order\'s details.')),
          for (final p in plans ?? const <Map<String, dynamic>>[])
            ListTile(
              title: Text('${p['title']}'),
              subtitle: Text('${p['when']}'),
              // order detail mein "reorder" se cart bharta hai
              onTap: p['order_id'] == null
                  ? null
                  : () => Navigator.of(context).push<void>(
                      MaterialPageRoute<void>(builder: (_) => OrderDetailScreen(orderId: p['order_id'] as int))),
              leading: Switch(
                  value: p['active'] == true,
                  onChanged: (v) => _send({'action': v ? 'on' : 'off', 'id': p['id']})),
              trailing: IconButton(tooltip: trx('Remove'), 
                  icon: const Icon(Icons.delete_outline),
                  onPressed: () => _send({'action': 'delete', 'id': p['id']})),
            ),
        ]),
      ),
    );
  }
}
