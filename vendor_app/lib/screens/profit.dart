import 'package:flutter/material.dart';

import '../services/api.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Profit report (sirf owner). Hisaab poora server par hota hai; app sirf dikhati hai.
Future<void> openProfitScreen(BuildContext context) => pushScoped<void>(context, const ProfitScreen());

class ProfitScreen extends StatefulWidget {
  const ProfitScreen({super.key});

  @override
  State<ProfitScreen> createState() => _ProfitScreenState();
}

class _ProfitScreenState extends State<ProfitScreen> {
  String _period = 'month';

  (DateTime, DateTime) _range() {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    return switch (_period) {
      'week' => (DateTime(now.year, now.month, now.day - 6), today),
      'last' => (DateTime(now.year, now.month - 1, 1), DateTime(now.year, now.month, 0)),
      _ => (DateTime(now.year, now.month, 1), today),
    };
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Profit')),
      body: Column(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
          child: Wrap(spacing: 8, children: [
            for (final p in const [('week', 'Last 7 days'), ('month', 'This month'), ('last', 'Last month')])
              ChoiceChip(label: Text(p.$2), selected: _period == p.$1, onSelected: (_) => setState(() => _period = p.$1)),
          ]),
        ),
        Expanded(
          child: LoadView<Map<String, dynamic>>(
            key: ValueKey(_period), // muddat badalte hi naya load
            loader: () {
              final r = _range();
              return Api.profit(ymdOf(r.$1), ymdOf(r.$2));
            },
            builder: (context, d, reload) => _report(d),
          ),
        ),
      ]),
    );
  }

  Widget _report(Map<String, dynamic> d) {
    final rows = listOfMaps(d['rows']);
    final profit = toD(d['profit']);
    final incomplete = d['incomplete'] == true;
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(incomplete ? 'Profit (incomplete)' : 'Profit', style: const TextStyle(color: kMuted)),
              Text(rs(d['profit']),
                  style: TextStyle(fontSize: 32, fontWeight: FontWeight.w900, color: profit < 0 ? kBad : kOk)),
              Text('${dateText(s(d['from']))} - ${dateText(s(d['to']))}', style: const TextStyle(color: kMuted)),
              const Divider(),
              _kv('Your share', rs(d['share'])),
              if (toD(d['unknown_share']) != 0) _kv('Sales without purchase cost (not counted)', rs(d['unknown_share'])),
              _kv('Cost of goods sold', rs(d['cogs'])),
              if (toD(d['counter_sales']) != 0) ...[
                _kv('Counter sales', rs(d['counter_sales'])),
                _kv('Counter cost of goods', rs(d['counter_cogs'])),
                if (toD(d['counter_unknown']) != 0) _kv('Counter sales without cost (not counted)', rs(d['counter_unknown'])),
                _kv('Counter profit (included above)', rs(d['counter_profit'])),
              ],
              _kv('Expenses', rs(d['expenses'])),
              if (toD(d['returns']) != 0) _kv('Sale returns (already deducted)', rs(d['returns'])),
            ]),
          ),
        ),
        if (incomplete)
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 6),
            child: Text('Some items have no purchase entry, so their profit is unknown. Add them in Purchases.',
                style: TextStyle(color: kWarn, fontSize: 13)),
          ),
        if (rows.isEmpty)
          const EmptyState(icon: Icons.bar_chart, title: 'No sales in this period')
        else
          for (final r in rows)
            Card(
              child: ListTile(
                title: Text(s(r['name']), style: const TextStyle(fontWeight: FontWeight.w800)),
                subtitle: Text('Sold ${s(r['units']).replaceAll(RegExp(r'\.0$'), '')}  -  Share ${rs(r['share'])}'
                    '${r['cost'] == null ? '' : '  -  Cost ${rs(r['cost'])}'}'),
                trailing: r['profit'] == null
                    ? const Text('Cost unknown', style: TextStyle(color: kWarn))
                    : Text(rs(r['profit']),
                        style: TextStyle(fontWeight: FontWeight.w800, color: toD(r['profit']) < 0 ? kBad : kOk)),
              ),
            ),
      ],
    );
  }

  Widget _kv(String k, String v) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(children: [Expanded(child: Text(k)), Text(v, style: const TextStyle(fontWeight: FontWeight.w700))]),
      );
}
