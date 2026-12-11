import 'package:flutter/material.dart';

import '../services/api.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Web Step 8 (V-C): Performance - store quality score (0-100), accept rate, prep time, rating, cancel, disputes.
/// Hisaab web wale `vendor_perf_rules` ka; pichhli barabar muddat se muqabla server karta hai.
Future<void> openPerformanceScreen(BuildContext context) => pushScoped<void>(context, const PerformanceScreen());

class PerformanceScreen extends StatefulWidget {
  const PerformanceScreen({super.key});

  @override
  State<PerformanceScreen> createState() => _PerformanceScreenState();
}

class _PerformanceScreenState extends State<PerformanceScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  String _range = '7d';
  static const _ranges = {'today': 'Today', '7d': '7 days', '30d': '30 days', 'month': 'This month'};

  Color _tone(String t) => t == 'good' ? kOk : (t == 'warn' ? kWarn : kBad);

  String _pct(dynamic v) => v == null ? '-' : '${numText(toD(v))}%';

  String _delta(dynamic v, {bool lowerBetter = false}) {
    if (v == null) return '';
    final x = toD(v);
    if (x == 0) return 'pichhli muddat jaisa';
    final up = x > 0;
    final good = lowerBetter ? !up : up;
    return '${up ? '+' : ''}${numText(x)} ${good ? '(better)' : '(worse)'}';
  }

  Widget _row(String k, String v, {String? sub}) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Expanded(child: Text(k)),
          Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
            Text(v, style: const TextStyle(fontWeight: FontWeight.w800)),
            if (sub != null && sub.isNotEmpty) Text(sub, style: const TextStyle(color: kMuted, fontSize: 11)),
          ]),
        ]),
      );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Performance')),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: () => Api.performance(_range),
        builder: (context, d, reload) {
          final m = asMap(d['metrics']);
          final minOrders = toI(d['min_orders'], 5);
          final orders = toI(m['orders']);
          final tips = [for (final t in (d['tips'] as List? ?? const [])) s(t)];
          final reasons = listOfMaps(d['top_reasons']);
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              Wrap(spacing: 6, children: [
                for (final e in _ranges.entries)
                  ChoiceChip(
                    label: Text(e.value),
                    selected: _range == e.key,
                    onSelected: (_) {
                      setState(() => _range = e.key);
                      reload();
                    },
                  ),
              ]),
              Text('${s(d['start'])} to ${s(d['end'])}', style: const TextStyle(color: kMuted, fontSize: 12)),
              const SizedBox(height: 8),
              if (orders == 0)
                const EmptyState(icon: Icons.speed, title: 'No orders in this period',
                    message: 'The score will appear here once orders arrive.')
              else ...[
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Row(children: [
                        Text(m['score'] == null ? '-' : '${toI(m['score'])}',
                            style: TextStyle(fontSize: 42, fontWeight: FontWeight.w900, color: _tone(s(m['score_tone'])))),
                        const Text(' / 100', style: TextStyle(color: kMuted)),
                        const Spacer(),
                        Chip(label: Text(s(m['score_label'])), backgroundColor: _tone(s(m['score_tone'])).withValues(alpha: 0.12)),
                      ]),
                      if (m['score_delta'] != null) Text('Vs previous period: ${_delta(m['score_delta'])}', style: const TextStyle(color: kMuted, fontSize: 12)),
                      if (orders < minOrders)
                        Padding(
                          padding: const EdgeInsets.only(top: 6),
                          child: Text('Only $orders orders - with fewer than $minOrders, the score estimate is less reliable.',
                              style: const TextStyle(color: kWarn, fontSize: 12)),
                        ),
                    ]),
                  ),
                ),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(children: [
                      _row('Orders', '$orders', sub: 'previous period: ${toI(d['prev_orders'])}'),
                      _row('Acceptance rate', _pct(m['accept_rate']), sub: _delta(m['accept_delta'])),
                      _row('Rejected / missed', '${toI(m['rejected'])} / ${toI(m['missed'])}'),
                      _row('Cancellation rate', _pct(m['cancel_rate']), sub: _delta(m['cancel_delta'], lowerBetter: true)),
                      _row('Prep time (promised / actual)', '${s(m['prep_promised_text'])} / ${s(m['prep_actual_text'])}',
                          sub: toI(m['prep_n']) > 0 ? 'on time: ${_pct(m['prep_on_time_pct'])} (${toI(m['prep_n'])} orders)' : 'no data yet'),
                      _row('Rating', m['rating'] == null ? '-' : '${m['rating']} (${toI(m['rating_n'])})'),
                      _row('Disputes', '${toI(m['disputes'])}'),
                    ]),
                  ),
                ),
                if (reasons.isNotEmpty)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        const Text('Rejection reasons', style: TextStyle(fontWeight: FontWeight.w800)),
                        for (final r in reasons) Text('${s(r['label'])}: ${toI(r['n'])}'),
                      ]),
                    ),
                  ),
                if (tips.isNotEmpty)
                  Card(
                    color: kWarnBg,
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        const Text('Tips', style: TextStyle(fontWeight: FontWeight.w800, color: kWarn)),
                        for (final t in tips) Padding(padding: const EdgeInsets.only(top: 6), child: Text('- $t')),
                      ]),
                    ),
                  ),
              ],
            ],
          );
        },
      ),
    );
  }
}
