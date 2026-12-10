import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Web Step 7 (V-B): Item schedule - kis waqt / kis din kaun sa item available ho.
/// Schedule ke bahar item customer ko nazar aata hai magar order nahi hota (web jaisa). Waqt khali = poora din,
/// din khali = har din. Dono waqt ya dono khali.
Future<void> openItemScheduleScreen(BuildContext context) => pushScoped<void>(context, const ItemScheduleScreen());

class ItemScheduleScreen extends StatefulWidget {
  const ItemScheduleScreen({super.key});

  @override
  State<ItemScheduleScreen> createState() => _ItemScheduleScreenState();
}

class _ItemScheduleScreenState extends State<ItemScheduleScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  String _q = '';
  bool _onlyScheduled = false;

  Future<void> _edit(Map<String, dynamic> row) async {
    final changed = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => AppScope(state: AppScope.read(context), child: _ScheduleSheet(row: row)),
    );
    if (changed == true) _key.currentState?.reload();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Item schedule')),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: Api.itemSchedule,
        builder: (context, d, reload) {
          final all = listOfMaps(d['items']);
          final rows = all.where((r) {
            if (_onlyScheduled && r['has_schedule'] != true) return false;
            return _q.isEmpty || s(r['name']).toLowerCase().contains(_q.toLowerCase());
          }).toList();
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              Text('${toI(d['scheduled'])} / ${toI(d['total'])} items par schedule laga hai. '
                  'Schedule ke bahar item dikhta hai magar order nahi hota.',
                  style: const TextStyle(color: kMuted, fontSize: 13)),
              const SizedBox(height: 10),
              TextField(
                decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Item dhoondein'),
                onChanged: (v) => setState(() => _q = v.trim()),
              ),
              const SizedBox(height: 6),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Sirf schedule wale'),
                value: _onlyScheduled,
                onChanged: (v) => setState(() => _onlyScheduled = v),
              ),
              if (all.isEmpty)
                const EmptyState(icon: Icons.schedule, title: 'Koi approved item nahi',
                    message: 'Pehle products add karein aur approval ka intezar karein.')
              else if (rows.isEmpty)
                const EmptyState(icon: Icons.search_off, title: 'Kuch nahi mila')
              else
                for (final r in rows) _rowCard(r),
            ],
          );
        },
      ),
    );
  }

  Widget _rowCard(Map<String, dynamic> r) {
    final has = r['has_schedule'] == true;
    final off = r['off_now'] == true;
    return Card(
      child: ListTile(
        onTap: () => _edit(r),
        leading: CircleAvatar(
          backgroundColor: (off ? kBad : (has ? kPrimary : kMuted)).withValues(alpha: 0.12),
          child: Icon(has ? Icons.schedule : Icons.all_inclusive, color: off ? kBad : (has ? kPrimary : kMuted)),
        ),
        title: Text(s(r['name']), maxLines: 2, overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontWeight: FontWeight.w700)),
        subtitle: Text(
          has ? '${s(r['text'])}${off ? '  -  abhi band' : ''}' : 'Poora din available',
          style: TextStyle(color: off ? kBad : kMuted),
        ),
        trailing: const Icon(Icons.chevron_right),
      ),
    );
  }
}

class _ScheduleSheet extends StatefulWidget {
  final Map<String, dynamic> row;
  const _ScheduleSheet({required this.row});

  @override
  State<_ScheduleSheet> createState() => _ScheduleSheetState();
}

class _ScheduleSheetState extends State<_ScheduleSheet> {
  static const _dayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  late TimeOfDay? _from = _parse(s(widget.row['avail_from']));
  late TimeOfDay? _to = _parse(s(widget.row['avail_to']));
  late final Set<int> _days = {for (final d in (widget.row['days'] as List? ?? const [])) toI(d)};
  bool _saving = false;
  String? _error;

  static TimeOfDay? _parse(String v) {
    final p = v.split(':');
    if (p.length < 2) return null;
    final h = int.tryParse(p[0]);
    final m = int.tryParse(p[1]);
    return (h == null || m == null) ? null : TimeOfDay(hour: h, minute: m);
  }

  static String _hhmm(TimeOfDay? t) =>
      t == null ? '' : '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

  Future<void> _pick(bool from) async {
    final t = await showTimePicker(
        context: context, initialTime: (from ? _from : _to) ?? const TimeOfDay(hour: 9, minute: 0));
    if (t != null) setState(() => from ? _from = t : _to = t);
  }

  Future<void> _save({bool clear = false}) async {
    if (!clear && (_from == null) != (_to == null)) {
      setState(() => _error = 'Shuru aur khatam, dono waqt likhein (ya dono khali chhodein).');
      return;
    }
    final st = AppScope.read(context);
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final r = await Api.saveItemSchedule(toI(widget.row['id']),
          from: _hhmm(_from), to: _hhmm(_to), days: _days.toList()..sort(), clear: clear);
      st.toast(s(r['message']));
      if (mounted) Navigator.of(context).pop(true);
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(16, 0, 16, MediaQuery.of(context).viewInsets.bottom + 16),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(s(widget.row['name']), style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
            const SizedBox(height: 12),
            Row(children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: _saving ? null : () => _pick(true),
                  icon: const Icon(Icons.access_time),
                  label: Text(_from == null ? 'Shuru waqt' : _from!.format(context)),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: _saving ? null : () => _pick(false),
                  icon: const Icon(Icons.access_time_filled),
                  label: Text(_to == null ? 'Khatam waqt' : _to!.format(context)),
                ),
              ),
            ]),
            if (_from != null || _to != null)
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton(
                    onPressed: _saving ? null : () => setState(() => _from = _to = null),
                    child: const Text('Waqt hatayein (poora din)')),
              ),
            const SizedBox(height: 8),
            const Text('Din (khali = har din)', style: TextStyle(fontWeight: FontWeight.w700)),
            Wrap(
              spacing: 6,
              children: [
                for (var i = 0; i < 7; i++)
                  FilterChip(
                    label: Text(_dayNames[i]),
                    selected: _days.contains(i),
                    onSelected: _saving ? null : (v) => setState(() => v ? _days.add(i) : _days.remove(i)),
                  ),
              ],
            ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(_error!, style: const TextStyle(color: kBad, fontWeight: FontWeight.w600)),
              ),
            const SizedBox(height: 14),
            FilledButton(
              onPressed: _saving ? null : () => _save(),
              child: _saving
                  ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Text('Save karein'),
            ),
            if (widget.row['has_schedule'] == true)
              TextButton(
                onPressed: _saving ? null : () => _save(clear: true),
                style: TextButton.styleFrom(foregroundColor: kBad),
                child: const Text('Schedule hata dein'),
              ),
          ],
        ),
      ),
    );
  }
}
