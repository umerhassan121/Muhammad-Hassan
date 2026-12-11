import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Web Step 7 (V-B): Disputes - customer ki shikayat par store ka jawab. List (Open / Closed) + detail + jawab (ek hi dafa).
/// Privacy: customer ka sirf pehla naam. Jawab 1000 akshar tak, photo optional.
Future<void> openDisputesScreen(BuildContext context) => pushScoped<void>(context, const DisputesScreen());

class DisputesScreen extends StatefulWidget {
  const DisputesScreen({super.key});

  @override
  State<DisputesScreen> createState() => _DisputesScreenState();
}

class _DisputesScreenState extends State<DisputesScreen> with SingleTickerProviderStateMixin {
  late final TabController _tc = TabController(length: 2, vsync: this);
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _openKey = GlobalKey();
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _closedKey = GlobalKey();

  @override
  void dispose() {
    _tc.dispose();
    super.dispose();
  }

  Future<void> _open(Map<String, dynamic> r) async {
    await pushScoped<void>(context, DisputeDetailScreen(id: toI(r['id'])));
    _openKey.currentState?.reload();
    _closedKey.currentState?.reload();
  }

  Widget _tab(String tab, GlobalKey<LoadViewState<Map<String, dynamic>>> key) {
    return LoadView<Map<String, dynamic>>(
      key: key,
      loader: () => Api.disputes(tab),
      builder: (context, d, reload) {
        final rows = listOfMaps(d['items']);
        if (rows.isEmpty) {
          return ListView(physics: const AlwaysScrollableScrollPhysics(), children: [
            EmptyState(
              icon: Icons.report_problem_outlined,
              title: tab == 'open' ? 'No open disputes' : 'No closed disputes',
              message: tab == 'open' ? 'Customer complaints will appear here.' : null,
            ),
          ]);
        }
        return ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
          children: [
            for (final r in rows)
              Card(
                child: ListTile(
                  onTap: () => _open(r),
                  title: Text('#${s(r['order_no'])}  -  ${s(r['reason_label'])}',
                      style: const TextStyle(fontWeight: FontWeight.w800)),
                  subtitle: Text('${s(r['customer'])}  -  ${dateTimeText(s(r['created_at']))}\n${s(r['status_label'])}'),
                  isThreeLine: true,
                  trailing: r['needs_response'] == true
                      ? const Chip(label: Text('Respond'), backgroundColor: kWarnBg, labelStyle: TextStyle(color: kWarn, fontWeight: FontWeight.w700))
                      : (r['responded'] == true ? const Icon(Icons.check_circle, color: kOk) : const Icon(Icons.chevron_right)),
                ),
              ),
          ],
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Disputes'),
        bottom: TabBar(controller: _tc, tabs: const [Tab(text: 'Open'), Tab(text: 'Closed')]),
      ),
      body: TabBarView(controller: _tc, children: [_tab('open', _openKey), _tab('closed', _closedKey)]),
    );
  }
}

class DisputeDetailScreen extends StatefulWidget {
  final int id;
  const DisputeDetailScreen({super.key, required this.id});

  @override
  State<DisputeDetailScreen> createState() => _DisputeDetailScreenState();
}

class _DisputeDetailScreenState extends State<DisputeDetailScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  final TextEditingController _reply = TextEditingController();
  File? _photo;
  bool _sending = false;
  String? _error;

  @override
  void dispose() {
    _reply.dispose();
    super.dispose();
  }

  Future<void> _pickPhoto() async {
    final x = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 1280, imageQuality: 80);
    if (x != null && mounted) setState(() => _photo = File(x.path));
  }

  Future<void> _send(int maxChars) async {
    final text = _reply.text.trim();
    if (text.isEmpty) {
      setState(() => _error = 'A response is required.');
      return;
    }
    if (text.length > maxChars) {
      setState(() => _error = 'Response must be under $maxChars characters.');
      return;
    }
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Send response?'),
        content: const Text('You can respond only once. It cannot be changed after sending.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Send')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    final st = AppScope.read(context);
    setState(() {
      _sending = true;
      _error = null;
    });
    try {
      final r = await Api.replyDispute(widget.id, text, photo: _photo);
      st.toast(s(r['message']));
      _reply.clear();
      _photo = null;
      _key.currentState?.reload();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Widget _box(String title, Widget child) => Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
            const SizedBox(height: 8),
            child,
          ]),
        ),
      );

  Widget _img(String url) => Padding(
        padding: const EdgeInsets.only(top: 8),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(12),
          child: Image.network(Api.absUrl(url), height: 180, fit: BoxFit.cover,
              errorBuilder: (_, __, ___) => const SizedBox.shrink()),
        ),
      );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Dispute')),
      body: LoadView<Map<String, dynamic>>(
        key: _key,
        loader: () => Api.disputeDetail(widget.id),
        builder: (context, root, reload) {
          final d = asMap(root['dispute']);
          final items = listOfMaps(d['items']);
          final maxChars = toI(d['max_chars'], 1000);
          final canReply = d['needs_response'] == true;
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            children: [
              _box('Order #${s(d['order_no'])}', Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('${s(d['customer'])}  -  ${s(d['status_label'])}', style: const TextStyle(color: kMuted)),
                const SizedBox(height: 6),
                for (final i in items) Text('${numText(i['qty'])} x ${s(i['name'])}  -  ${rs(i['total'])}'),
                const SizedBox(height: 6),
                Text('Total: ${rs(d['order_total'])}', style: const TextStyle(fontWeight: FontWeight.w800)),
              ])),
              _box('Complaint: ${s(d['reason_label'])}', Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(s(d['description']).isEmpty ? '(no details)' : s(d['description'])),
                if (s(d['photo']).isNotEmpty) _img(s(d['photo'])),
              ])),
              if (d['is_open'] != true)
                _box('Faisla', Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(s(d['resolution_label']).isEmpty ? s(d['status_label']) : s(d['resolution_label'])),
                  if (toD(d['refund_amount']) > 0) Text('Refund: ${rs(d['refund_amount'])}'),
                  if (s(d['admin_note']).isNotEmpty) Text(s(d['admin_note']), style: const TextStyle(color: kMuted)),
                ])),
              if (d['responded'] == true)
                _box('Your response', Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(s(d['my_response'])),
                  if (s(d['my_photo']).isNotEmpty) _img(s(d['my_photo'])),
                  const SizedBox(height: 4),
                  Text(dateTimeText(s(d['responded_at'])), style: const TextStyle(color: kMuted, fontSize: 12)),
                ])),
              if (canReply)
                _box('Your response', Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  TextField(
                    controller: _reply,
                    maxLines: 5,
                    maxLength: maxChars,
                    enabled: !_sending,
                    decoration: const InputDecoration(hintText: 'Write your response...'),
                  ),
                  Row(children: [
                    OutlinedButton.icon(
                      onPressed: _sending ? null : _pickPhoto,
                      icon: const Icon(Icons.photo_outlined),
                      label: Text(_photo == null ? 'Photo (optional)' : 'Change photo'),
                    ),
                    if (_photo != null)
                      IconButton(onPressed: _sending ? null : () => setState(() => _photo = null), icon: const Icon(Icons.close)),
                  ]),
                  if (_error != null)
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(_error!, style: const TextStyle(color: kBad, fontWeight: FontWeight.w600)),
                    ),
                  const SizedBox(height: 10),
                  FilledButton(
                    onPressed: _sending ? null : () => _send(maxChars),
                    child: _sending
                        ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                        : const Text('Send response'),
                  ),
                ])),
            ],
          );
        },
      ),
    );
  }
}
