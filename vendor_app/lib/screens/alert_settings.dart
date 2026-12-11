import 'package:flutter/material.dart';
import 'package:permission_handler/permission_handler.dart';

import '../services/prefs.dart';
import '../theme.dart';
import '../widgets/notice_card.dart';
import '../widgets/section_title.dart';
import 'permissions_help.dart';

/// Phase V16: kaun si alert kaise aaye (banner / awaaz / vibration).
///
/// Ye switches sirf is phone par aur sirf tab lagte hain jab **app khuli ho**. App band / background ho to notification Android
/// khud dikhata hai - uski awaaz ya on/off Android ki notification settings ("Naye orders" / "Baqi updates") se hota hai.
Future<void> openAlertSettingsScreen(BuildContext context) {
  return Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const AlertSettingsScreen()));
}

class AlertSettingsScreen extends StatefulWidget {
  const AlertSettingsScreen({super.key});

  @override
  State<AlertSettingsScreen> createState() => _AlertSettingsScreenState();
}

class _AlertSettingsScreenState extends State<AlertSettingsScreen> {
  Widget _sw(String title, String sub, bool value, Future<void> Function(bool) save) {
    return SwitchListTile(
      value: value,
      onChanged: (v) async {
        setState(() {}); // switch foran
        await save(v);
        if (mounted) setState(() {});
      },
      title: Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
      subtitle: Text(sub, style: const TextStyle(color: Colors.black54, fontSize: 12.5)),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Alert settings')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const NoticeCard(
            level: NoticeLevel.info,
            text: 'These switches apply only while the app is open. When the app is closed or the screen is locked, alerts follow Android\'s own settings.',
          ),
          const SectionTitle('New order (while app is open)'),
          Card(
            child: Column(
              children: [
                _sw('Top banner', 'A bar at the top of the screen when a new order arrives', Prefs.orderBanner, Prefs.setOrderBanner),
                const Divider(height: 1),
                _sw('Sound', 'Beep on a new order', Prefs.orderSound, Prefs.setOrderSound),
                const Divider(height: 1),
                _sw('Vibration', 'Vibrate twice on a new order', Prefs.orderVibrate, Prefs.setOrderVibrate),
              ],
            ),
          ),
          const SectionTitle('Other alerts (while app is open)'),
          Card(
            child: _sw('Top banner', 'Alerts for cancellations, rider cash, reviews and stock', Prefs.updateBanner,
                Prefs.setUpdateBanner),
          ),
          const SectionTitle('When the app is closed'),
          Card(
            child: Column(
              children: [
                ListTile(
                  onTap: () async {
                    try {
                      await openAppSettings();
                    } catch (_) {}
                  },
                  leading: const Icon(Icons.settings_outlined, color: kTeal),
                  title: const Text('Android notification settings', style: TextStyle(fontWeight: FontWeight.w700)),
                  subtitle: const Text('Notifications > "New orders" / "Other updates": change sound or turn off',
                      style: TextStyle(color: Colors.black54, fontSize: 12.5)),
                  trailing: const Icon(Icons.open_in_new, size: 20),
                ),
                const Divider(height: 1),
                ListTile(
                  onTap: () => Navigator.of(context)
                      .push(MaterialPageRoute<void>(builder: (_) => const PermissionsHelpScreen())),
                  leading: const Icon(Icons.notifications_active_outlined, color: kTeal),
                  title: const Text('Alerts & permissions', style: TextStyle(fontWeight: FontWeight.w700)),
                  subtitle: const Text('Permission, unrestricted battery, phone status',
                      style: TextStyle(color: Colors.black54, fontSize: 12.5)),
                  trailing: const Icon(Icons.chevron_right),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
        ],
      ),
    );
  }
}
