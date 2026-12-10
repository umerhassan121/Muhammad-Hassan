import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../utils.dart';
import '../widgets/load_view.dart';

/// Step 9 (Part 4): branches, nayi branch aur store switch.
Future<void> openBranchesScreen(BuildContext context) => pushScoped<void>(context, const BranchesScreen());

class BranchesScreen extends StatefulWidget {
  const BranchesScreen({super.key});

  @override
  State<BranchesScreen> createState() => _BranchesScreenState();
}

class _BranchesScreenState extends State<BranchesScreen> {
  final _key = GlobalKey<LoadViewState<Map<String, dynamic>>>();
  bool _busy = false;

  Future<void> _run(Future<void> Function() job) async {
    if (_busy) return;
    _busy = true;
    final st = AppScope.read(context);
    try {
      await job();
    } on ApiException catch (e) {
      if (!await st.handleApiError(e)) st.toast(e.message);
    } finally {
      _busy = false;
    }
  }

  Future<void> _switch(int id) => _run(() async {
        final nav = Navigator.of(context);
        await Api.switchStore(id);
        nav.popUntil((r) => r.isFirst);
        Api.onStoreSwitched?.call();
      });

  Future<void> _add() async {
    final name = TextEditingController();
    final address = TextEditingController();
    final phone = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Nayi branch'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            TextField(controller: name, decoration: const InputDecoration(labelText: 'Branch ka naam')),
            TextField(controller: address, decoration: const InputDecoration(labelText: 'Poora pata')),
            TextField(controller: phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Phone (optional)')),
          ]),
        ),
        actions: [FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Banayein'))],
      ),
    );
    if (ok != true || !mounted) return;
    await _run(() async {
      await Api.branchAction({'action': 'add', 'branch_name': name.text, 'address': address.text, 'phone': phone.text});
      _key.currentState?.reload();
    });
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Branches')),
        body: LoadView<Map<String, dynamic>>(
          key: _key,
          loader: Api.branches,
          builder: (context, d, reload) => RefreshIndicator(
            onRefresh: reload,
            child: ListView(padding: const EdgeInsets.all(16), children: [
              for (final b in listOfMaps(d['stores']))
                Card(
                  child: ListTile(
                    title: Text(s(b['name'])),
                    subtitle: Text(s(b['city'])),
                    trailing: b['active'] == true ? const Icon(Icons.check_circle) : const Icon(Icons.swap_horiz),
                    onTap: b['active'] == true ? null : () => _switch(toI(b['id'])),
                  ),
                ),
              if (d['can_add'] == true) OutlinedButton.icon(onPressed: _add, icon: const Icon(Icons.add), label: const Text('Nayi branch')),
              const Text('Branch delete aur products copy web portal se karein.'),
            ]),
          ),
        ),
      );
}
