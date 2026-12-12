import 'package:flutter/material.dart';

import '../models/notifications.dart';
import '../services/api.dart';
import '../services/app_state.dart';
import '../services/push.dart';
import '../l10n/strings.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/content_width.dart';
import '../widgets/section_header.dart';
import '../widgets/skeleton.dart';
import 'help_screen.dart';
import 'login.dart';
import 'permissions_help.dart';
import '../widgets/app_card.dart';

/// Settings (Phase C16): alert ki pasand (Order updates / Offers - server par), phone ke alert ka status,
/// zaban, app ka version, privacy policy. Account tab se khulta hai.
class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> with WidgetsBindingObserver {
  NotificationPrefs? _prefs;
  ApiException? _error;
  bool _loading = true;
  bool _saving = false;
  bool? _phoneAlerts; // phone ki settings mein notification ijazat
  bool? _phoneOffers; // 'Offers' channel phone ki settings mein on?

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      _checkPhone();
      if (AppScope.read(context).loggedIn) {
        _load();
      } else {
        setState(() => _loading = false);
      }
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState s) {
    // Phone ki settings se wapas aaye: status dobara dekho
    if (s == AppLifecycleState.resumed && mounted) _checkPhone();
  }

  Future<void> _checkPhone() async {
    final on = await Push.notificationsOn();
    final offers = await Push.channelOn(Push.offersChannel);
    if (!mounted) return;
    setState(() {
      _phoneAlerts = on;
      _phoneOffers = offers;
    });
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final p = await Api.notificationPrefs();
      if (!mounted) return;
      setState(() {
        _prefs = p;
        _loading = false;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _error = ApiException(trx('Something went wrong. Please try again.'), 0);
        _loading = false;
      });
    }
  }

  /// Switch foran badalta hai; server mana kare / net na ho to wapis purani halat + paigham.
  Future<void> _set({bool? orderUpdates, bool? offers}) async {
    final old = _prefs;
    if (old == null || _saving) return;
    setState(() {
      _saving = true;
      _prefs = old.copyWith(orderUpdates: orderUpdates, offers: offers);
    });
    try {
      final saved = await Api.saveNotificationPrefs(orderUpdates: orderUpdates, offers: offers);
      if (!mounted) return;
      setState(() {
        _prefs = saved;
        _saving = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _prefs = old;
        _saving = false;
      });
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(e is ApiException ? e.message : context.tr('Could not save. Please try again.'))));
    }
  }

  void _openPhoneHelp() => Navigator.of(context)
      .push<void>(MaterialPageRoute<void>(builder: (_) => const PermissionsHelpScreen()));

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(context.tr('Settings'))),
      body: ListView(
        padding: const EdgeInsets.only(bottom: 24),
        children: [
          ContentWidth(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SectionHeader(title: context.tr('Notifications')),
                _notificationsCard(state),
                SectionHeader(title: context.tr('Language')),
                _card([
                  for (final (code, name) in const [('en', 'English'), ('ur', 'اردو')])
                    ListTile(
                      leading: const Icon(Icons.translate_rounded, color: kOrange),
                      title: Text(name),
                      trailing: (context.isUrdu ? 'ur' : 'en') == code
                          ? const Icon(Icons.check_circle_rounded, color: kGreen)
                          : null,
                      onTap: () => AppLang.set(code),
                    ),
                ]),
                SectionHeader(title: context.tr('App')),
                _card([
                  ListTile(
                    leading: const Icon(Icons.help_outline_rounded, color: kOrange),
                    title: Text(context.tr('Help and FAQ')),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () => Navigator.of(context)
                        .push<void>(MaterialPageRoute<void>(builder: (_) => const HelpScreen())),
                  ),
                  ListTile(
                    leading: const Icon(Icons.privacy_tip_outlined, color: kOrange),
                    title: Text(context.tr('Privacy Policy')),
                    trailing: const Icon(Icons.open_in_new, size: 18),
                    onTap: () async {
                      final ok = await openUrl(Api.absUrl('/privacy-policy/'));
                      if (!ok && context.mounted) {
                        ScaffoldMessenger.of(context)
                          ..hideCurrentSnackBar()
                          ..showSnackBar(SnackBar(content: Text(context.tr('Could not open link.'))));
                      }
                    },
                  ),
                  ListTile(
                    leading: Icon(Icons.info_outline_rounded, color: kOrange),
                    title: Text(context.tr('App version')),
                    trailing: Text(kAppVersion, style: TextStyle(color: kMuted)),
                  ),
                ]),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _card(List<Widget> rows) {
    final out = <Widget>[];
    for (var i = 0; i < rows.length; i++) {
      if (i > 0) out.add(const Divider(height: 1, color: kBorder));
      out.add(rows[i]);
    }
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12),
      child: AppCard(child: Column(children: out)),
    );
  }

  Widget _notificationsCard(AppState state) {
    if (!state.loggedIn) {
      return Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12),
        child: AppCard(
          child: EmptyStateInline(
            text: context.tr('Log in to change your alert preferences.'),
            action: FilledButton(
              onPressed: () => Navigator.of(context)
                  .push<bool>(MaterialPageRoute<bool>(builder: (_) => const LoginScreen())),
              child: Text(context.tr('Login')),
            ),
          ),
        ),
      );
    }
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.symmetric(horizontal: 12),
        child: SkeletonList(count: 2, height: 64),
      );
    }
    final p = _prefs;
    if (p == null) {
      return Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12),
        child: AppCard(
          child: EmptyStateInline(
            text: context.tr(_error?.message ?? 'Could not load your preferences.'),
            action: OutlinedButton.icon(
              onPressed: _load,
              icon: const Icon(Icons.refresh_rounded),
              label: Text(context.tr('Try again')),
            ),
          ),
        ),
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (_phoneAlerts == false)
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
            child: Material(
              color: kDangerSoft,
              borderRadius: BorderRadius.circular(14),
              child: ListTile(
                leading: Icon(Icons.notifications_off_rounded, color: kDanger),
                title: Text(context.tr('Notifications are off on your phone'),
                    style: TextStyle(fontWeight: FontWeight.w800)),
                subtitle: Text(context.tr('You won\'t get order alerts. Tap to turn them on.')),
                trailing: const Icon(Icons.chevron_right),
                onTap: _openPhoneHelp,
              ),
            ),
          ),
        _card([
          SwitchListTile(
            secondary: const Icon(Icons.receipt_long_outlined, color: kOrange),
            title: Text(context.tr('Order updates')),
            subtitle: Text(context.tr('Accepted, being prepared, rider, on the way, delivered. Even if turned off, updates will still show in your inbox.')),
            value: p.orderUpdates,
            onChanged: _saving ? null : (v) => _set(orderUpdates: v),
          ),
          SwitchListTile(
            secondary: const Icon(Icons.local_offer_outlined, color: kOrange),
            title: Text(context.tr('Offers and coupons')),
            subtitle: Text(_phoneOffers == false
                ? context.tr('The "Offers" channel is off in your phone settings.')
                : context.tr('News about new offers and coupons.')),
            value: p.offers,
            onChanged: _saving ? null : (v) => _set(offers: v),
          ),
          ListTile(
            leading: const Icon(Icons.phonelink_setup_rounded, color: kOrange),
            title: Text(context.tr('This phone\'s alerts')),
            subtitle: Text(context.tr('Permission, battery and alert status')),
            trailing: const Icon(Icons.chevron_right),
            onTap: _openPhoneHelp,
          ),
        ]),
      ],
    );
  }
}

/// Card ke andar chhota paigham + button (login / retry).
class EmptyStateInline extends StatelessWidget {
  final String text;
  final Widget? action;
  const EmptyStateInline({super.key, required this.text, this.action});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        children: [
          Text(text, textAlign: TextAlign.center, style: const TextStyle(color: kMuted)),
          if (action != null) ...[const SizedBox(height: 12), action!],
        ],
      ),
    );
  }
}
