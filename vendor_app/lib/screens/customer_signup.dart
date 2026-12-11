import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../utils.dart';
import '../widgets/load_view.dart';

/// Create a customer account for someone who finds sign-up difficult (name + phone only).
Future<void> openCustomerSignupScreen(BuildContext context) =>
    pushScoped<void>(context, const CustomerSignupScreen());

class CustomerSignupScreen extends StatefulWidget {
  const CustomerSignupScreen({super.key});

  @override
  State<CustomerSignupScreen> createState() => _CustomerSignupScreenState();
}

class _CustomerSignupScreenState extends State<CustomerSignupScreen> {
  final _name = TextEditingController();
  final _phone = TextEditingController();
  final _address = TextEditingController();
  final _city = TextEditingController();
  bool _busy = false;

  @override
  void dispose() {
    _name.dispose();
    _phone.dispose();
    _address.dispose();
    _city.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy) return;
    setState(() => _busy = true);
    final st = AppScope.read(context);
    try {
      final d = await Api.createCustomer({
        'name': _name.text,
        'phone': _phone.text,
        'address': _address.text,
        'city': _city.text,
      });
      if (!mounted) return;
      _name.clear();
      _phone.clear();
      _address.clear();
      _city.clear();
      await _showResult(d);
    } on ApiException catch (e) {
      if (e.code == 'phone_exists') {
        if (mounted) await _offerResend();
      } else if (!await st.handleApiError(e)) {
        st.toast(e.message);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Phone already registered: offer a NEW one-tap login link (the server allows it only for an account the
  /// customer has never logged in to).
  Future<void> _offerResend() async {
    final phone = _phone.text;
    final choice = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Already registered'),
        content: const Text('This phone number already has an account.\n\n'
            '• New link: for a customer who has not logged in yet.\n'
            '• Reset password: customer forgot the password (only for a customer who ordered from your shop).'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          OutlinedButton(onPressed: () => Navigator.pop(ctx, 'link'), child: const Text('New link')),
          FilledButton(onPressed: () => Navigator.pop(ctx, 'reset'), child: const Text('Reset password')),
        ],
      ),
    );
    if (choice == null || !mounted) return;
    final st = AppScope.read(context);
    try {
      if (choice == 'reset') {
        final d = await Api.resetCustomerPassword(phone);
        if (!mounted) return;
        await _showResetResult(d);
      } else {
        final d = await Api.resendCustomerLink(phone);
        if (!mounted) return;
        await _showLinkResult(d);
      }
    } on ApiException catch (e) {
      if (!await st.handleApiError(e)) st.toast(e.message);
    }
  }

  Future<void> _showResetResult(Map<String, dynamic> d) {
    final cust = d['customer'] is Map ? Map<String, dynamic>.from(d['customer'] as Map) : <String, dynamic>{};
    final password = s(d['temp_password']);
    final text = s(d['message_text']);
    final url = s(d['whatsapp_url']);
    return showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => AlertDialog(
        title: const Text('Password reset'),
        content: SingleChildScrollView(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
            Text(s(cust['name']), style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            Text('Phone: ${s(cust['phone'])}'),
            const SizedBox(height: 8),
            const Text('New temporary password (shown only once):'),
            SelectableText(password, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800, letterSpacing: 1.5)),
            const SizedBox(height: 8),
            const Text('Send this to the customer on WhatsApp. The old password no longer works.'),
          ]),
        ),
        actions: [
          TextButton(
            onPressed: () async {
              await Clipboard.setData(ClipboardData(text: text));
              if (ctx.mounted) AppScope.read(ctx).toast('Message copied.');
            },
            child: const Text('Copy message'),
          ),
          FilledButton.icon(
            onPressed: () async {
              if (!await openUrl(url) && ctx.mounted) AppScope.read(ctx).toast('Could not open WhatsApp.');
            },
            icon: const Icon(Icons.send),
            label: const Text('WhatsApp'),
          ),
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Done')),
        ],
      ),
    );
  }

  Future<void> _showLinkResult(Map<String, dynamic> d) {
    final cust = d['customer'] is Map ? Map<String, dynamic>.from(d['customer'] as Map) : <String, dynamic>{};
    final text = s(d['message_text']);
    final url = s(d['whatsapp_url']);
    return showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => AlertDialog(
        title: const Text('New login link'),
        content: SingleChildScrollView(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
            Text(s(cust['name']), style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            Text('Phone: ${s(cust['phone'])}'),
            const SizedBox(height: 8),
            const Text('Send this to the customer. The link works once and is valid for 3 days.'),
          ]),
        ),
        actions: [
          TextButton(
            onPressed: () async {
              await Clipboard.setData(ClipboardData(text: text));
              if (ctx.mounted) AppScope.read(ctx).toast('Message copied.');
            },
            child: const Text('Copy message'),
          ),
          FilledButton.icon(
            onPressed: () async {
              if (!await openUrl(url) && ctx.mounted) AppScope.read(ctx).toast('Could not open WhatsApp.');
            },
            icon: const Icon(Icons.send),
            label: const Text('WhatsApp'),
          ),
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Done')),
        ],
      ),
    );
  }

  Future<void> _showResult(Map<String, dynamic> d) {
    final cust = d['customer'] is Map ? Map<String, dynamic>.from(d['customer'] as Map) : <String, dynamic>{};
    final password = s(d['temp_password']);
    final text = s(d['message_text']);
    final url = s(d['whatsapp_url']);
    return showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => AlertDialog(
        title: const Text('Account created'),
        content: SingleChildScrollView(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
            Text(s(cust['name']), style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            Text('Phone: ${s(cust['phone'])}'),
            const SizedBox(height: 8),
            const Text('Temporary password (shown only once):'),
            SelectableText(password, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800, letterSpacing: 1.5)),
            const SizedBox(height: 8),
            const Text('Send these details to the customer. They log in with their phone number and this password, '
                'then change it from Account > Change password.'),
          ]),
        ),
        actions: [
          TextButton(
            onPressed: () async {
              await Clipboard.setData(ClipboardData(text: text));
              if (ctx.mounted) AppScope.read(ctx).toast('Message copied.');
            },
            child: const Text('Copy message'),
          ),
          FilledButton.icon(
            onPressed: () async {
              if (!await openUrl(url) && ctx.mounted) AppScope.read(ctx).toast('Could not open WhatsApp.');
            },
            icon: const Icon(Icons.send),
            label: const Text('WhatsApp'),
          ),
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Done')),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Create customer account')),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          const Text('For a customer who finds sign-up difficult. Enter their name and phone number; '
              'the address is optional.'),
          const SizedBox(height: 16),
          TextField(
            controller: _name,
            textCapitalization: TextCapitalization.words,
            decoration: const InputDecoration(labelText: 'Full name'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _phone,
            keyboardType: TextInputType.phone,
            decoration: const InputDecoration(labelText: 'Phone (03xx...)'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _address,
            decoration: const InputDecoration(labelText: 'Full address (optional)'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _city,
            decoration: const InputDecoration(labelText: 'City (needed if you enter an address)'),
          ),
          const SizedBox(height: 20),
          FilledButton(
            onPressed: _busy ? null : _submit,
            child: _busy
                ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                : const Text('Create account'),
          ),
        ]),
      );
}
