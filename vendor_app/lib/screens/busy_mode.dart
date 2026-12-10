import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';

/// Web Step 7 (V-B): Busy (pause) mode - kuch der ke liye naye orders band, khud khul jata hai.
/// Ye store ke Open/Closed switch se alag hai (store khula rehta hai, bas naye orders ruk jate hain).
Future<void> showBusyModeSheet(BuildContext context) {
  final st = AppScope.read(context);
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => AppScope(state: st, child: const _BusySheet()),
  );
}

class _BusySheet extends StatefulWidget {
  const _BusySheet();

  @override
  State<_BusySheet> createState() => _BusySheetState();
}

class _BusySheetState extends State<_BusySheet> {
  Map<String, dynamic>? _d;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final st = AppScope.read(context);
    try {
      final d = await Api.pauseState();
      if (mounted) setState(() {
        _d = d;
        _error = null;
      });
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _set(int minutes) async {
    if (_busy) return;
    final st = AppScope.read(context);
    setState(() => _busy = true);
    try {
      final r = await Api.setPause(minutes);
      st.toast(s(r['message']));
      await st.refresh();
      if (mounted) Navigator.of(context).pop();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final d = _d;
    final paused = d?['paused'] == true;
    final choices = [for (final c in (d?['choices'] as List? ?? const [15, 30, 60, 120])) toI(c)];
    return Padding(
      padding: EdgeInsets.fromLTRB(16, 0, 16, MediaQuery.of(context).padding.bottom + 16),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text('Busy mode', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
          const SizedBox(height: 6),
          const Text('Naye orders kuch der ke liye ruk jate hain; jo orders aa chuke hain wo chalte rahenge. '
              'Waqt poora hone par khud khul jata hai.',
              style: TextStyle(color: kMuted, fontSize: 13)),
          const SizedBox(height: 12),
          if (d == null && _error == null) const Center(child: Padding(padding: EdgeInsets.all(16), child: CircularProgressIndicator())),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Row(children: [
                Expanded(child: Text(_error!, style: const TextStyle(color: kBad, fontWeight: FontWeight.w600))),
                TextButton(onPressed: _load, child: const Text('Dobara')),
              ]),
            ),
          if (d != null) ...[
            if (paused)
              Container(
                padding: const EdgeInsets.all(12),
                margin: const EdgeInsets.only(bottom: 10),
                decoration: BoxDecoration(color: kWarnBg, borderRadius: BorderRadius.circular(12)),
                child: Text('Busy mode chalu hai - ${s(d['until_text'])} tak naye orders band.',
                    style: const TextStyle(color: kWarn, fontWeight: FontWeight.w800)),
              ),
            Wrap(spacing: 8, runSpacing: 8, children: [
              for (final m in choices)
                FilledButton.tonal(
                  onPressed: _busy ? null : () => _set(m),
                  child: Text(m == 60 ? '1 ghanta' : (m == 120 ? '2 ghante' : '$m minute')),
                ),
            ]),
            if (paused) ...[
              const SizedBox(height: 10),
              FilledButton(
                onPressed: _busy ? null : () => _set(0),
                child: const Text('Busy mode band karein'),
              ),
            ],
          ],
        ],
      ),
    );
  }
}
