import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../services/api.dart';
import '../services/guest_rules.dart';
import '../services/guest_store.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/auth_scaffold.dart';
import '../widgets/busy_button.dart';
import '../widgets/notice_card.dart';
import '../l10n/strings.dart';

/// Guest ka phone verify: server WhatsApp par 6-digit OTP bhejta hai (5 minute valid).
/// Screen khulte hi OTP chala jata hai, resend ka timer chalta hai.
/// Kamyab hone par verified `otp_token` GuestStore mein save hota hai aur `Navigator.pop(token)`; wapas jane par null.
class GuestOtpScreen extends StatefulWidget {
  final String phone;
  final String name;
  const GuestOtpScreen({super.key, required this.phone, this.name = ''});

  @override
  State<GuestOtpScreen> createState() => _GuestOtpScreenState();
}

class _GuestOtpScreenState extends State<GuestOtpScreen> {
  final _code = TextEditingController();
  Timer? _timer;
  bool _sending = true;
  bool _verifying = false;
  int _cooldown = 0;
  String? _info;
  String? _error;
  // OTP bheja hi na ja sake (otp_unavailable / blocked / phone_registered ...): code likhne ka faida nahi
  bool _fatal = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _send();
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    _code.dispose();
    super.dispose();
  }

  void _startCooldown(int seconds) {
    _timer?.cancel();
    setState(() => _cooldown = seconds);
    if (seconds <= 0) return;
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (!mounted) {
        t.cancel();
        return;
      }
      if (_cooldown <= 1) {
        t.cancel();
        setState(() => _cooldown = 0);
      } else {
        setState(() => _cooldown--);
      }
    });
  }

  Future<void> _send() async {
    if (_cooldown > 0) return;
    setState(() {
      _sending = true;
      _error = null;
    });
    try {
      final r = await Api.guestOtpSend(widget.phone, name: widget.name);
      if (!mounted) return;
      setState(() {
        _info = r.message.isEmpty ? trx('OTP sent on WhatsApp.') : r.message;
        _sending = false;
      });
      _startCooldown(r.resendAfter);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.isNetwork ? e.message : guestErrorMessage(e.code, e.message);
        _sending = false;
        _fatal = const {'otp_unavailable', 'blocked', 'phone_registered', 'guest_disabled', 'phone'}.contains(e.code);
      });
      if (e.code == 'wait') _startCooldown(toI(e.data['resend_after'], 60));
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _error = trx('Could not send the OTP. Please try again.');
        _sending = false;
      });
    }
  }

  Future<void> _verify() async {
    if (_verifying) return;
    final code = _code.text.trim();
    if (code.length != 6) {
      setState(() => _error = trx('Enter the 6-digit OTP'));
      return;
    }
    FocusScope.of(context).unfocus();
    setState(() {
      _verifying = true;
      _error = null;
    });
    try {
      final r = await Api.guestOtpVerify(widget.phone, code);
      if (r.otpToken.isEmpty) {
        if (mounted) setState(() => _error = trx('Could not verify the OTP. Please try again.'));
      } else {
        await GuestStore.saveOtpToken(widget.phone, r.otpToken, r.validMinutes);
        if (!mounted) return;
        Navigator.of(context).pop(r.otpToken);
        return;
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.isNetwork ? e.message : guestErrorMessage(e.code, e.message));
    } catch (_) {
      if (mounted) setState(() => _error = trx('Could not verify the OTP. Please try again.'));
    }
    if (mounted) setState(() => _verifying = false);
  }

  @override
  Widget build(BuildContext context) {
    return AuthScaffold(
      appBarTitle: 'Verify phone',
      showLogo: false,
      title: trx('Enter OTP'),
      subtitle: 'A 6-digit code was sent on WhatsApp to ${widget.phone} (valid for 5 minutes)',
      children: [
        if (_sending) ...[
          const Center(child: Padding(padding: EdgeInsets.all(12), child: CircularProgressIndicator())),
          const SizedBox(height: 8),
          Text(trx('Sending OTP...'), textAlign: TextAlign.center, style: TextStyle(color: kMuted)),
        ] else if (_fatal) ...[
          if (_error != null) NoticeCard(text: _error!, level: NoticeLevel.error),
          const SizedBox(height: 16),
          OutlinedButton(onPressed: () => Navigator.of(context).pop(), child: Text(trx('Back'))),
        ] else ...[
          if (_info != null) ...[
            NoticeCard(text: _info!, level: NoticeLevel.info),
            const SizedBox(height: 16),
          ],
          TextField(
            controller: _code,
            keyboardType: TextInputType.number,
            textAlign: TextAlign.center,
            maxLength: 6,
            autofocus: true,
            inputFormatters: [FilteringTextInputFormatter.digitsOnly],
            style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w800, letterSpacing: 10),
            decoration: const InputDecoration(counterText: '', hintText: '------'),
            onChanged: (v) {
              if (_error != null) setState(() => _error = null);
              if (v.length == 6) _verify();
            },
            onSubmitted: (_) => _verify(),
          ),
          const SizedBox(height: 12),
          if (_error != null) ...[
            NoticeCard(text: _error!, level: NoticeLevel.error),
            const SizedBox(height: 12),
          ],
          BusyButton(label: trx('Verify'), busy: _verifying, onPressed: _verify),
          const SizedBox(height: 8),
          TextButton(
            onPressed: (_cooldown > 0 || _verifying) ? null : _send,
            child: Text(_cooldown > 0 ? 'Resend code ($_cooldown sec)' : trx('Resend code')),
          ),
          TextButton(
            onPressed: _verifying ? null : () => Navigator.of(context).pop(),
            child: Text(trx('Cancel')),
          ),
        ],
      ],
    );
  }
}
