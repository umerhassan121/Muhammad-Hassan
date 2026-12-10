import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Web Step 8 (V-C): Promote (sponsored store). Request bhejein; payment shop ko dene ke baad admin chalu karta hai.
/// Chalti / pending promotion par roz ka budget; neeche impressions, clicks, orders, kharch ki report.
Future<void> openPromoteScreen(BuildContext context) => pushScoped<void>(context, const PromoteScreen());

class PromoteScreen extends StatefulWidget {
  const PromoteScreen({super.key});

  @override
  State<PromoteScreen> createState() => _PromoteScreenState();
}

class _PromoteScreenState extends State<PromoteScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  final TextEditingController _budget = TextEditingController();
  final String _reqKey = newRequestKey();
  int _days = 30;
  bool _busy = false;
  bool _budgetSeeded = false;

  @override
  void dispose() {
    _budget.dispose();
    super.dispose();
  }

  Future<void> _act(String action) async {
    if (_busy) return;
    final st = AppScope.read(context);
    setState(() => _busy = true);
    try {
      final r = await Api.promoteAction(
          {'action': action, 'daily_budget': _budget.text.trim(), if (action == 'request') 'request_key': _reqKey},
          days: _days);
      st.toast(s(r['message']));
      _budgetSeeded = false;
      _key.currentState?.reload();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      st.toast(e.message);
      _key.currentState?.reload();
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _statCell(String label, String value) => Expanded(
        child: Column(children: [
          Text(value, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
          Text(label, style: const TextStyle(color: kMuted, fontSize: 11)),
        ]),
      );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Promote')),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: () => Api.promote(days: _days),
        builder: (context, d, reload) {
          final cfg = asMap(d['config']);
          final running = d['running'] is Map ? asMap(d['running']) : null;
          final pending = d['pending'] is Map ? asMap(d['pending']) : null;
          final today = d['today'] is Map ? asMap(d['today']) : null;
          final rep = asMap(d['report']);
          final tot = asMap(rep['total']);
          final rows = listOfMaps(rep['rows']);
          final target = running ?? pending;
          if (!_budgetSeeded) {
            _budgetSeeded = true;
            final b = toD(target?['daily_budget']);
            _budget.text = b > 0 ? numText(b) : '';
          }
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(
                      running != null ? 'Aap ka store sponsored hai' : (pending != null ? 'Request intezar mein' : 'Store ko sab se upar layein'),
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 6),
                    if (running != null)
                      Text('${s(running['starts_on'])} se ${s(running['ends_on'])} tak', style: const TextStyle(color: kOk, fontWeight: FontWeight.w700))
                    else if (pending != null)
                      const Text('Payment shop ko bhejein. Confirm hote hi store upar aa jayega.', style: TextStyle(color: kWarn))
                    else
                      Text('${rs(cfg['price'])} mein ${toI(cfg['days'])} din. Customer ke click par kharch: ${rs(cfg['cpc'])}. '
                          'Payment shop ko dene ke baad admin chalu karega.',
                          style: const TextStyle(color: kMuted, fontSize: 13)),
                    if (today != null) ...[
                      const SizedBox(height: 6),
                      Text('Aaj ka kharch: ${rs(today['spent'])}${toD(today['budget']) > 0 ? ' / ${rs(today['budget'])}' : ''}'
                          '${today['exhausted'] == true ? '  (hadd poori, aaj ke liye ruk gaya)' : ''}',
                          style: TextStyle(fontWeight: FontWeight.w700, color: today['exhausted'] == true ? kBad : null)),
                    ],
                    const SizedBox(height: 10),
                    TextField(
                      controller: _budget,
                      enabled: !_busy,
                      keyboardType: TextInputType.number,
                      decoration: InputDecoration(
                        labelText: 'Roz ka budget (Rs, khali = koi hadd nahi)',
                        helperText: toD(cfg['min_budget']) > 0 ? 'Kam az kam ${rs(cfg['min_budget'])}' : null,
                      ),
                    ),
                    const SizedBox(height: 8),
                    if (target == null)
                      FilledButton.icon(
                        onPressed: _busy ? null : () => _act('request'),
                        icon: const Icon(Icons.campaign_outlined),
                        label: Text('Promotion ki request bhejein (${rs(cfg['price'])})'),
                      )
                    else
                      OutlinedButton(onPressed: _busy ? null : () => _act('budget'), child: const Text('Budget save karein')),
                  ]),
                ),
              ),
              const SizedBox(height: 8),
              Row(children: [
                const Expanded(child: Text('Report', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800))),
                for (final n in const [7, 30, 90])
                  Padding(
                    padding: const EdgeInsets.only(left: 6),
                    child: ChoiceChip(
                      label: Text('$n din'),
                      selected: _days == n,
                      onSelected: (_) {
                        setState(() => _days = n);
                        reload();
                      },
                    ),
                  ),
              ]),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(children: [
                    Row(children: [
                      _statCell('Impressions', numText(toI(tot['impressions']))),
                      _statCell('Clicks', numText(toI(tot['clicks']))),
                      _statCell('CTR', '${tot['ctr']}%'),
                    ]),
                    const SizedBox(height: 10),
                    Row(children: [
                      _statCell('Orders', numText(toI(tot['orders']))),
                      _statCell('Order value', rs(tot['order_value'])),
                      _statCell('Kharch', rs(tot['spend'])),
                    ]),
                    if (tot['cost_per_order'] != null) ...[
                      const SizedBox(height: 8),
                      Text('Har order ki lagat: ${rs(tot['cost_per_order'])}', style: const TextStyle(color: kMuted, fontSize: 12)),
                    ],
                  ]),
                ),
              ),
              if (rows.isEmpty)
                const EmptyState(icon: Icons.bar_chart, title: 'Abhi report nahi', message: 'Promotion chalne par roz ka hisaab yahan aayega.')
              else
                for (final r in rows)
                  ListTile(
                    dense: true,
                    title: Text(s(r['day'])),
                    subtitle: Text('${toI(r['impressions'])} dekha, ${toI(r['clicks'])} click, ${toI(r['orders'])} order'),
                    trailing: Text(rs(r['spend']), style: const TextStyle(fontWeight: FontWeight.w700)),
                  ),
              if (listOfMaps(d['history']).isNotEmpty) ...[
                const Padding(
                  padding: EdgeInsets.fromLTRB(2, 12, 2, 4),
                  child: Text('Pehli promotions', style: TextStyle(fontWeight: FontWeight.w800)),
                ),
                for (final h in listOfMaps(d['history']))
                  ListTile(
                    dense: true,
                    title: Text('${s(h['starts_on'])} - ${s(h['ends_on'])}'),
                    trailing: Text(s(h['status_label'])),
                  ),
              ],
            ],
          );
        },
      ),
    );
  }
}
