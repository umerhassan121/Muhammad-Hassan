import 'package:flutter/material.dart';

import '../services/api.dart';

/// Rider tip aur bari gari ke kiraye ka jawab. Kuch lagu na ho to chhupa rehta hai.
class OrderExtrasCard extends StatefulWidget {
  const OrderExtrasCard({super.key, required this.orderId, required this.stage, required this.onChanged});
  final int orderId;
  final String stage;
  final VoidCallback onChanged;

  @override
  State<OrderExtrasCard> createState() => _OrderExtrasCardState();
}

class _OrderExtrasCardState extends State<OrderExtrasCard> {
  Map<String, dynamic>? _x;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _run();
  }

  @override
  void didUpdateWidget(OrderExtrasCard old) {
    super.didUpdateWidget(old);
    _run(); // order refresh hua to yeh bhi taza
  }

  Future<void> _repeat() async {
    final time = await showTimePicker(context: context, initialTime: const TimeOfDay(hour: 8, minute: 0));
    if (time == null || !mounted) return;
    final freq = await showDialog<String>(
      context: context,
      builder: (c) => SimpleDialog(title: const Text('Kitni dafa?'), children: [
        SimpleDialogOption(onPressed: () => Navigator.pop(c, 'daily'), child: const Text('Rozana')),
        SimpleDialogOption(onPressed: () => Navigator.pop(c, 'weekly'), child: const Text('Har hafte (aaj ke din)')),
      ]),
    );
    if (freq == null || !mounted) return;
    var msg = 'Repeat order save ho gaya. Yaad dihani aayegi.';
    try {
      await Api.repeatPlans({
        'action': 'create',
        'id': widget.orderId,
        'frequency': freq,
        'weekday': DateTime.now().weekday - 1,
        'time': '${time.hour.toString().padLeft(2, '0')}:${time.minute.toString().padLeft(2, '0')}',
      });
    } catch (e) {
      msg = '$e';
    }
    if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  Future<void> _complain(List reasons) async {
    String reason = '${reasons.first[0]}';
    final text = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('Shikayat'),
          content: Column(mainAxisSize: MainAxisSize.min, children: [
            DropdownButton<String>(
              isExpanded: true,
              value: reason,
              items: [for (final r in reasons) DropdownMenuItem(value: '${r[0]}', child: Text('${r[1]}'))],
              onChanged: (v) => set(() => reason = v!),
            ),
            TextField(controller: text, maxLines: 3, decoration: const InputDecoration(labelText: 'Tafseel')),
          ]),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Nahi')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Bhejein')),
          ],
        ),
      ),
    );
    if (ok == true && mounted) await _run(action: 'dispute', more: {'reason': reason, 'description': text.text.trim()});
  }

  Future<void> _run({String? action, int? amount, Map<String, String>? more}) async {
    if (_busy) return;
    _busy = true;
    if (action != null) setState(() {});
    try {
      final x = await Api.orderExtras(widget.orderId, action: action, amount: amount, more: more);
      if (mounted) setState(() => _x = x);
      if (action != null && mounted) widget.onChanged();
    } catch (e) {
      if (action != null && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      _busy = false;
      if (mounted) setState(() {});
    }
  }

  Future<void> _confirm(String text, String action, [int? amount]) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(content: Text(text), actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Nahi')),
        FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Haan')),
      ]),
    );
    if (ok == true && mounted) await _run(action: action, amount: amount);
  }

  @override
  Widget build(BuildContext context) {
    final x = _x;
    if (x == null) return const SizedBox.shrink();
    final tipped = (x['tipped'] as num?) ?? 0;
    final children = <Widget>[
      if (x['fare_pending'] == true) ...[
        Text('Bari gari ka kiraya: Rs. ${x['fare']}'),
        Wrap(spacing: 8, children: [
          FilledButton(
              onPressed: _busy ? null : () => _confirm('Kiraya manzoor karein?', 'approve'),
              child: const Text('Manzoor')),
          OutlinedButton(
              onPressed: _busy ? null : () => _confirm('Radd karne se order cancel ho jayega.', 'decline'),
              child: const Text('Radd karein')),
        ]),
      ],
      if (x['can_tip'] == true) ...[
        Text('Rider ko tip (wallet: Rs. ${x['wallet']})'),
        Wrap(spacing: 8, children: [
          for (final p in (x['presets'] as List))
            OutlinedButton(
                onPressed: _busy ? null : () => _confirm('Rs. $p tip bhejein?', 'tip', (p as num).toInt()),
                child: Text('Rs. $p')),
        ]),
      ],
      if (x['can_dispute'] == true)
        TextButton(
            onPressed: _busy ? null : () => _complain(x['reasons'] as List),
            child: const Text('Masla report karein')),
      if ('${x['dispute']}'.isNotEmpty) Text('Shikayat: ${x['dispute']}'),
      TextButton(onPressed: _repeat, child: const Text('Is order ko repeat karein')),
      if (tipped > 0) Text('Aap ne Rs. $tipped tip di. Shukriya!'),
    ];
    if (children.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: children),
        ),
      ),
    );
  }
}
