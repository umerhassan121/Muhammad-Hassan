import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/load_view.dart';

/// Web Step 8 (V-C): Financial statements (commission / VAT). Pichhle 12 mahine ya apni tareekhen; statement dekhein
/// aur PDF share karein (WhatsApp / email). Hisaab web wale `vendor_statement` ka, server par.
Future<void> openStatementsScreen(BuildContext context) => pushScoped<void>(context, const StatementsScreen());

class StatementsScreen extends StatefulWidget {
  const StatementsScreen({super.key});

  @override
  State<StatementsScreen> createState() => _StatementsScreenState();
}

class _StatementsScreenState extends State<StatementsScreen> {
  Future<void> _custom() async {
    final now = DateTime.now();
    final r = await showDateRangePicker(
      context: context,
      firstDate: now.subtract(const Duration(days: 365)),
      lastDate: now,
      helpText: 'Statement period (maximum 1 year)',
    );
    if (r == null || !mounted) return;
    String f(DateTime d) => '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
    await pushScoped<void>(context, StatementDetailScreen(title: '${f(r.start)} to ${f(r.end)}', params: {'from': f(r.start), 'to': f(r.end)}));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Statements')),
      body: LoadView<Map<String, dynamic>>(
        loader: Api.statementMonths,
        builder: (context, d, reload) {
          final months = listOfMaps(d['months']);
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              Text('Commission and VAT (${numText(toD(d['vat_pct']))}%) account. Choose a month or your own dates.',
                  style: const TextStyle(color: kMuted, fontSize: 13)),
              const SizedBox(height: 8),
              OutlinedButton.icon(onPressed: _custom, icon: const Icon(Icons.date_range), label: const Text('Choose custom dates')),
              const SizedBox(height: 8),
              for (final m in months)
                Card(
                  child: ListTile(
                    onTap: () => pushScoped<void>(context, StatementDetailScreen(title: s(m['label']), params: {'month': s(m['key'])})),
                    leading: Icon(Icons.receipt_long, color: m['has_data'] == true ? kPrimary : kMuted),
                    title: Text(s(m['label']), style: const TextStyle(fontWeight: FontWeight.w700)),
                    subtitle: Text(m['has_data'] == true ? 'Statement available' : 'No transactions this month'),
                    trailing: const Icon(Icons.chevron_right),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}

class StatementDetailScreen extends StatefulWidget {
  final String title;
  final Map<String, String> params;
  const StatementDetailScreen({super.key, required this.title, required this.params});

  @override
  State<StatementDetailScreen> createState() => _StatementDetailScreenState();
}

class _StatementDetailScreenState extends State<StatementDetailScreen> {
  bool _sharing = false;

  Future<void> _share() async {
    if (_sharing) return;
    final st = AppScope.read(context);
    setState(() => _sharing = true);
    try {
      final f = await Api.statementPdf(widget.params);
      await Share.shareXFiles([XFile.fromData(f.bytes, mimeType: f.mime, name: f.name)],
          fileNameOverrides: [f.name], text: 'Statement ${widget.title}');
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      st.toast(e.message);
    } catch (_) {
      st.toast('Could not share. Please try again.');
    } finally {
      if (mounted) setState(() => _sharing = false);
    }
  }

  Widget _kv(String k, String v, {bool bold = false, Color? color}) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(children: [
          Expanded(child: Text(k, style: TextStyle(fontWeight: bold ? FontWeight.w800 : FontWeight.w500))),
          Text(v, style: TextStyle(fontWeight: bold ? FontWeight.w900 : FontWeight.w700, color: color)),
        ]),
      );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.title),
        actions: [
          IconButton(
            tooltip: 'Share PDF',
            onPressed: _sharing ? null : _share,
            icon: _sharing
                ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.picture_as_pdf_outlined),
          ),
        ],
      ),
      body: LoadView<Map<String, dynamic>>(
        loader: () => Api.statement(widget.params),
        builder: (context, root, reload) {
          final x = asMap(root['statement']);
          final payouts = listOfMaps(x['payouts']);
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              Text('${s(x['number'])}\n${s(x['start'])} to ${s(x['end'])}', style: const TextStyle(color: kMuted, fontSize: 12)),
              const SizedBox(height: 8),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(children: [
                    _kv('Delivered orders', '${toI(x['orders_delivered'])}'),
                    _kv('Cancelled orders', '${toI(x['orders_cancelled'])}'),
                    _kv('Units', numText(toD(x['units']))),
                    const Divider(),
                    _kv('Total sales (gross)', rs(x['gross'])),
                    _kv('Deals discount', '- ${rs(x['deals'])}'),
                    if (toD(x['returns']) != 0) _kv('Sale returns', '- ${rs(x['returns'])}'),
                    _kv('Sales', rs(x['sales']), bold: true),
                    _kv('Commission (${numText(toD(x['commission_pct']))}%)', '- ${rs(x['commission'])}'),
                    _kv('VAT on commission (${numText(toD(x['vat_pct']))}%)', '- ${rs(x['vat'])}'),
                    _kv('Net for this period', rs(x['net']), bold: true),
                  ]),
                ),
              ),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(children: [
                    _kv('Opening balance', rs(x['opening'])),
                    _kv('Net for this period', '+ ${rs(x['net'])}'),
                    _kv('Payments made', '- ${rs(x['paid'])}'),
                    const Divider(),
                    _kv('Closing balance', rs(x['closing']), bold: true, color: toD(x['closing']) < 0 ? kBad : kOk),
                  ]),
                ),
              ),
              if (payouts.isNotEmpty)
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      const Text('Payments', style: TextStyle(fontWeight: FontWeight.w800)),
                      for (final p in payouts)
                        _kv('${dateTimeText(s(p['at']))}${s(p['reference']).isEmpty ? '' : '  ${s(p['reference'])}'}', rs(p['amount'])),
                    ]),
                  ),
                ),
              if (x['has_activity'] != true)
                const Padding(
                  padding: EdgeInsets.all(12),
                  child: Text('No transactions in this period.', style: TextStyle(color: kMuted)),
                ),
            ],
          );
        },
      ),
    );
  }
}
