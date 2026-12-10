import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../utils.dart';
import '../widgets/load_view.dart';

/// Step 9 (Part 1): Support tickets - list, naya ticket, baat-cheet, band / dobara kholna.
Future<void> openSupportScreen(BuildContext context) => pushScoped<void>(context, const SupportScreen());

const _status = {'open': 'Open', 'answered': 'Jawab aa gaya', 'closed': 'Band'};

class SupportScreen extends StatefulWidget {
  const SupportScreen({super.key});

  @override
  State<SupportScreen> createState() => _SupportScreenState();
}

class _SupportScreenState extends State<SupportScreen> {
  final _key = GlobalKey<LoadViewState<Map<String, dynamic>>>();
  List<Map<String, dynamic>> _cats = const [];

  Future<void> _new() async {
    final st = AppScope.read(context);
    final subject = TextEditingController();
    final body = TextEditingController();
    final reqKey = newRequestKey();
    var cat = _cats.isEmpty ? 'other' : s(_cats.first['key']);
    // Error par dialog khula rehta hai taake likha hua text zaya na ho.
    String? error;
    var busy = false;
    await showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setD) => AlertDialog(
          title: const Text('Naya ticket'),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              DropdownButtonFormField<String>(
                value: cat,
                isExpanded: true,
                items: [for (final c in _cats) DropdownMenuItem(value: s(c['key']), child: Text(s(c['label'])))],
                onChanged: (v) => cat = v ?? cat,
              ),
              TextField(controller: subject, maxLength: 120, decoration: const InputDecoration(labelText: 'Mauzu')),
              TextField(controller: body, maxLength: 2000, maxLines: 4, decoration: const InputDecoration(labelText: 'Tafseel')),
              if (error != null) Text(error!, style: TextStyle(color: Theme.of(ctx).colorScheme.error)),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            FilledButton(
              onPressed: busy
                  ? null
                  : () async {
                      setD(() => busy = true);
                      try {
                        final r = await Api.supportCreate(
                            {'subject': subject.text, 'body': body.text, 'category': cat, 'request_key': '$reqKey-${Object.hash(subject.text, body.text)}'});
                        st.toast(s(r['message']));
                        if (ctx.mounted) Navigator.pop(ctx);
                      } on ApiException catch (e) {
                        if (await st.handleApiError(e)) return;
                        if (ctx.mounted) {
                          setD(() {
                            busy = false;
                            error = e.message;
                          });
                        }
                      }
                    },
              child: const Text('Bhejein'),
            ),
          ],
        ),
      ),
    );
    _key.currentState?.reload();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Support tickets')),
        floatingActionButton: FloatingActionButton.extended(onPressed: _new, icon: const Icon(Icons.add), label: const Text('Naya ticket')),
        body: LoadView<Map<String, dynamic>>(
          key: _key,
          loader: () async {
            final d = await Api.supportTickets();
            _cats = listOfMaps(d['categories']);
            return d;
          },
          builder: (context, d, reload) {
            final list = listOfMaps(d['tickets']);
            return RefreshIndicator(
              onRefresh: reload,
              child: ListView(padding: const EdgeInsets.fromLTRB(16, 16, 16, 90), children: [
                if (list.isEmpty) const Padding(padding: EdgeInsets.all(32), child: Text('Abhi koi ticket nahi.', textAlign: TextAlign.center)),
                for (final t in list)
                  Card(
                    child: ListTile(
                      title: Text(s(t['subject'])),
                      subtitle: Text('${s(t['number'])} · ${_status[s(t['status'])] ?? s(t['status'])}'),
                      trailing: t['unread'] == true ? const Icon(Icons.mark_chat_unread) : const Icon(Icons.chevron_right),
                      onTap: () async {
                        await pushScoped<void>(context, TicketScreen(id: toI(t['id'])));
                        await reload();
                      },
                    ),
                  ),
              ]),
            );
          },
        ),
      );
}

class TicketScreen extends StatefulWidget {
  final int id;
  const TicketScreen({super.key, required this.id});

  @override
  State<TicketScreen> createState() => _TicketScreenState();
}

class _TicketScreenState extends State<TicketScreen> {
  final _key = GlobalKey<LoadViewState<Map<String, dynamic>>>();
  final _reply = TextEditingController();
  String _reqKey = newRequestKey();
  bool _busy = false;

  @override
  void dispose() {
    _reply.dispose();
    super.dispose();
  }

  Future<void> _act(String action) async {
    if (_busy || (action == 'reply' && _reply.text.trim().isEmpty)) return;
    final st = AppScope.read(context);
    setState(() => _busy = true);
    try {
      await Api.supportAction(widget.id, {'action': action, 'body': _reply.text.trim(), 'request_key': '$_reqKey-${_reply.text.hashCode}'});
      if (action == 'reply') {
        _reply.clear();
        _reqKey = newRequestKey();
      }
      _key.currentState?.reload();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      st.toast(e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Ticket')),
        body: LoadView<Map<String, dynamic>>(
          key: _key,
          loader: () => Api.supportTicket(widget.id),
          builder: (context, d, reload) {
            final t = asMap(d['ticket']);
            final closed = t['closed'] == true;
            return ListView(padding: const EdgeInsets.all(16), children: [
              Text(s(t['subject']), style: Theme.of(context).textTheme.titleMedium),
              for (final m in listOfMaps(d['messages']))
                Card(child: ListTile(title: Text(s(m['body'])), subtitle: Text(m['admin'] == true ? 'Support' : 'Aap'))),
              if (!closed) ...[
                TextField(controller: _reply, maxLength: 2000, maxLines: 3, decoration: const InputDecoration(labelText: 'Jawab likhein')),
                FilledButton(onPressed: _busy ? null : () => _act('reply'), child: const Text('Bhejein')),
              ],
              TextButton(
                onPressed: _busy ? null : () => _act(closed ? 'reopen' : 'close'),
                child: Text(closed ? 'Dobara kholein' : 'Ticket band karein'),
              ),
            ]);
          },
        ),
      );
}
