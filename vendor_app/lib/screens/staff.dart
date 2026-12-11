import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../utils.dart';
import '../widgets/load_view.dart';

/// Step 9 (Part 3B): staff add, role, band / chalu, password, hatana (sirf owner).
Future<void> openStaffScreen(BuildContext context) => pushScoped<void>(context, const StaffScreen());

const _roles = {'manager': 'Manager', 'orders': 'Orders only'};

class StaffScreen extends StatefulWidget {
  const StaffScreen({super.key});

  @override
  State<StaffScreen> createState() => _StaffScreenState();
}

class _StaffScreenState extends State<StaffScreen> {
  final _key = GlobalKey<LoadViewState<Map<String, dynamic>>>();
  bool _busy = false;

  Future<void> _send(Map<String, dynamic> body) async {
    if (_busy) return;
    _busy = true;
    final st = AppScope.read(context);
    try {
      await Api.staffAction(body);
      st.toast('Done.');
      _key.currentState?.reload();
    } on ApiException catch (e) {
      if (!await st.handleApiError(e)) st.toast(e.message);
    } finally {
      _busy = false;
    }
  }

  /// [add] ho to poora form, warna sirf naya password.
  Future<void> _form({bool add = true, int id = 0}) async {
    final name = TextEditingController();
    final phone = TextEditingController();
    final pass = TextEditingController();
    var role = 'orders';
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(add ? 'New staff' : 'New password'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            if (add) TextField(controller: name, decoration: const InputDecoration(labelText: 'Name')),
            if (add) TextField(controller: phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Phone')),
            TextField(controller: pass, obscureText: true, decoration: const InputDecoration(labelText: 'Password')),
            if (add)
              DropdownButtonFormField<String>(
                value: role,
                items: [for (final r in _roles.entries) DropdownMenuItem(value: r.key, child: Text(r.value))],
                onChanged: (v) => role = v ?? role,
              ),
          ]),
        ),
        actions: [FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save'))],
      ),
    );
    if (ok != true || !mounted) return;
    await _send({'action': add ? 'add' : 'password', 'id': id, 'name': name.text, 'phone': phone.text, 'password': pass.text, 'role': role});
  }

  Future<void> _menu(String v, Map<String, dynamic> r) async {
    final id = toI(r['id']);
    if (v == 'password') return _form(add: false, id: id);
    if (v == 'delete') {
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('Remove ${s(r['name'])}?'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Yes')),
          ],
        ),
      );
      if (ok != true || !mounted) return;
    }
    await _send({'action': v == 'delete' || v == 'toggle' ? v : 'role', 'id': id, 'role': v});
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Staff')),
        floatingActionButton: FloatingActionButton(onPressed: _form, child: const Icon(Icons.person_add)),
        body: LoadView<Map<String, dynamic>>(
          key: _key,
          loader: Api.staff,
          builder: (context, d, reload) => RefreshIndicator(
            onRefresh: reload,
            child: ListView(padding: const EdgeInsets.fromLTRB(16, 16, 16, 90), children: [
              if (listOfMaps(d['staff']).isEmpty) const Text('No staff yet.'),
              for (final r in listOfMaps(d['staff']))
                Card(
                  child: ListTile(
                    title: Text(s(r['name'])),
                    subtitle: Text('${s(r['phone'])} · ${_roles[s(r['role'])] ?? s(r['role'])}${r['active'] == true ? '' : ' · Off'}'),
                    trailing: PopupMenuButton<String>(
                      onSelected: (v) => _menu(v, r),
                      itemBuilder: (_) => [
                        for (final e in _roles.entries) PopupMenuItem(value: e.key, child: Text('Role: ${e.value}')),
                        PopupMenuItem(value: 'toggle', child: Text(r['active'] == true ? 'Turn off' : 'Turn on')),
                        const PopupMenuItem(value: 'password', child: Text('Change password')),
                        const PopupMenuItem(value: 'delete', child: Text('Remove')),
                      ],
                    ),
                  ),
                ),
            ]),
          ),
        ),
      );
}
