import 'package:flutter/material.dart';

import '../models/customer.dart';
import '../services/api.dart';
import '../services/app_state.dart';
import '../services/guest_store.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/auth_scaffold.dart';
import '../widgets/busy_button.dart';
import '../widgets/notice_card.dart';
import 'guest_otp_screen.dart';
import 'otp.dart';
import '../l10n/strings.dart';

/// Naya account (server `api/customer/register/` ke qaide). Kamyab hone par login ho jata hai,
/// phir (chahein to) phone verify ka screen, aur `Navigator.pop(true)`.
///
/// Guest se account (`guest: true`): naam / phone / address pehle se bhare, phone badla nahi ja sakta
/// (usi phone ke purane guest orders account mein aate hain). Submit par us phone ka WhatsApp OTP token chahiye
/// (GuestStore mein maujood ho to wahi, warna GuestOtpScreen). Kamyabi par guest ke local orders mit jate hain
/// (ab server par account mein hain), cart login ki tarah merge hota hai, aur `Navigator.pop(true)`.
class RegisterScreen extends StatefulWidget {
  final bool guest;
  final String initialName;
  final String initialPhone;
  final String initialAddress;
  const RegisterScreen({
    super.key,
    this.guest = false,
    this.initialName = '',
    this.initialPhone = '',
    this.initialAddress = '',
  });
  @override
  State<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends State<RegisterScreen> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _phone = TextEditingController();
  final _email = TextEditingController();
  final _city = TextEditingController();
  final _address = TextEditingController();
  final _pass = TextEditingController();
  final _confirm = TextEditingController();
  bool _hide = true;
  bool _accept = false;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    if (widget.guest) {
      _name.text = widget.initialName;
      _phone.text = widget.initialPhone;
      _address.text = widget.initialAddress;
    }
  }

  /// Guest ka verified token: pehle se save ho to wahi, warna OTP screen. null = verify nahi hua.
  Future<String?> _guestToken(String phone, {bool fresh = false}) async {
    if (!fresh) {
      final saved = await GuestStore.validOtpToken(phone);
      if (saved != null) return saved;
    }
    if (!mounted) return null;
    final tok = await Navigator.of(context).push<String>(MaterialPageRoute<String>(
        builder: (_) => GuestOtpScreen(phone: phone, name: _name.text.trim())));
    return (tok == null || tok.isEmpty) ? null : tok;
  }

  Future<AuthResult> _register(String phone, String? token) => Api.register(
        fullName: _name.text.trim(),
        phone: phone,
        email: _email.text.trim(),
        city: _city.text.trim(),
        address: _address.text.trim(),
        password: _pass.text,
        confirmPassword: _confirm.text,
        otpToken: token ?? '',
      );

  @override
  void dispose() {
    _name.dispose();
    _phone.dispose();
    _email.dispose();
    _city.dispose();
    _address.dispose();
    _pass.dispose();
    _confirm.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy) return; // double tap se do account nahi
    FocusScope.of(context).unfocus();
    if (!(_form.currentState?.validate() ?? false)) return;
    if (!_accept) {
      setState(() => _error = 'Please accept the Privacy Policy to create your account.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final phone = _phone.text.trim();
      AuthResult r;
      if (widget.guest) {
        var token = await _guestToken(phone);
        if (token == null) {
          if (mounted) {
            setState(() {
              _busy = false;
              _error = 'Please verify your phone number to create your account.';
            });
          }
          return;
        }
        try {
          r = await _register(phone, token);
        } on ApiException catch (e) {
          if (e.code != 'otp_required') rethrow;
          // token expire / ghalat nikla: naya OTP lekar ek baar dobara
          await GuestStore.clearOtpToken();
          token = await _guestToken(phone, fresh: true);
          if (token == null) rethrow;
          r = await _register(phone, token);
        }
        // Purane guest orders ab server par account mein hain: local list aur token mita do
        await GuestStore.clearOrders();
        await GuestStore.clearOtpToken();
      } else {
        r = await _register(phone, null);
      }
      if (!mounted) return;
      AppScope.read(context).onAuthenticated(r.customer, message: r.message);
      if (widget.guest) {
        // Phone pehle hi OTP se verify ho chuka hai: dobara OTP screen nahi
        Navigator.of(context).pop(true);
        return;
      }
      // Phone verify (OTP): "Baad mein" se chhod sakte hain, order se pehle zaroori ho to checkout phir poochega
      await Navigator.of(context)
          .push<bool>(MaterialPageRoute<bool>(builder: (_) => const OtpScreen(skippable: true)));
      if (mounted) Navigator.of(context).pop(true);
      return;
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    return AuthScaffold(
      appBarTitle: 'New account',
      showLogo: false,
      title: trx('Create your account'),
      subtitle: 'A few details, then start ordering',
      children: [
        Form(
          key: _form,
          child: AutofillGroup(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextFormField(
                  controller: _name,
                  textCapitalization: TextCapitalization.words,
                  textInputAction: TextInputAction.next,
                  autofillHints: const [AutofillHints.name],
                  decoration: InputDecoration(
                      labelText: trx('Full name'), prefixIcon: Icon(Icons.person_outline)),
                  validator: (v) => (v ?? '').trim().length < 3 ? 'Enter your full name' : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _phone,
                  readOnly: widget.guest, // guest ka phone wahi rahe jis par orders hain
                  keyboardType: TextInputType.phone,
                  textInputAction: TextInputAction.next,
                  autofillHints: const [AutofillHints.telephoneNumber],
                  decoration: InputDecoration(
                      labelText: trx('Phone (03xx...)'), prefixIcon: Icon(Icons.phone_outlined)),
                  validator: (v) {
                    final t = (v ?? '').trim();
                    if (t.isEmpty) return trx('Enter your phone number');
                    if (!isValidPhone(t)) return trx('Enter a valid phone number (03XXXXXXXXX)');
                    return null;
                  },
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _email,
                  keyboardType: TextInputType.emailAddress,
                  textInputAction: TextInputAction.next,
                  autofillHints: const [AutofillHints.email],
                  decoration: const InputDecoration(
                      labelText: 'Email (your OTP will be sent here)', prefixIcon: Icon(Icons.mail_outline)),
                  validator: (v) {
                    final t = (v ?? '').trim();
                    if (t.isEmpty) return 'Email is required (for OTP)';
                    if (!isValidEmail(t)) return 'Enter a valid email';
                    return null;
                  },
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _city,
                  textCapitalization: TextCapitalization.words,
                  textInputAction: TextInputAction.next,
                  autofillHints: const [AutofillHints.addressCity],
                  decoration: InputDecoration(
                      labelText: trx('City'), prefixIcon: Icon(Icons.location_city_outlined)),
                  validator: (v) => (v ?? '').trim().isEmpty ? 'Enter your city' : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _address,
                  minLines: 2,
                  maxLines: 3,
                  textCapitalization: TextCapitalization.sentences,
                  textInputAction: TextInputAction.next,
                  autofillHints: const [AutofillHints.fullStreetAddress],
                  decoration: InputDecoration(
                      labelText: trx('Full address (house / street / area)'),
                      prefixIcon: Icon(Icons.home_outlined)),
                  validator: (v) => (v ?? '').trim().length < 10 ? 'Enter your full address' : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  decoration: const InputDecoration(labelText: 'Friend\'s referral code (if any)'),
                  onChanged: (v) => Api.referralCode = v.trim(),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _pass,
                  obscureText: _hide,
                  textInputAction: TextInputAction.next,
                  autofillHints: const [AutofillHints.newPassword],
                  decoration: InputDecoration(
                    labelText: trx('Password'),
                    helperText: 'At least $kMinPassword characters, with letters and numbers',
                    prefixIcon: const Icon(Icons.lock_outline),
                    suffixIcon: IconButton(
                      tooltip: _hide ? 'Show password' : 'Hide password',
                      icon: Icon(_hide ? Icons.visibility_off_outlined : Icons.visibility_outlined),
                      onPressed: () => setState(() => _hide = !_hide),
                    ),
                  ),
                  validator: (v) => passwordProblem(v ?? '', [_name.text, _phone.text, _email.text]),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _confirm,
                  obscureText: _hide,
                  textInputAction: TextInputAction.done,
                  autofillHints: const [AutofillHints.newPassword],
                  decoration: InputDecoration(
                      labelText: trx('Re-enter password'), prefixIcon: Icon(Icons.lock_outline)),
                  validator: (v) => v != _pass.text ? trx('Both passwords must match') : null,
                  onFieldSubmitted: (_) => _submit(),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 8),
        CheckboxListTile(
          value: _accept,
          onChanged: _busy ? null : (v) => setState(() => _accept = v ?? false),
          controlAffinity: ListTileControlAffinity.leading,
          contentPadding: EdgeInsets.zero,
          dense: true,
          activeColor: kOrange,
          title: const Text('I agree to the Privacy Policy', style: TextStyle(fontSize: 14)),
        ),
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton.icon(
            onPressed: () => openUrl(Api.absUrl('/privacy-policy/')),
            icon: const Icon(Icons.open_in_new, size: 16),
            label: const Text('Read Privacy Policy'),
          ),
        ),
        if (_error != null) ...[
          NoticeCard(text: _error!, level: NoticeLevel.error),
          const SizedBox(height: 12),
        ],
        BusyButton(label: trx('Create account'), busy: _busy, onPressed: _submit),
      ],
    );
  }
}
