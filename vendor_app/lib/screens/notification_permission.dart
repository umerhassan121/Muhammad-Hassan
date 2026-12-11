import 'package:flutter/material.dart';
import 'package:permission_handler/permission_handler.dart';

import '../theme.dart';
import 'permissions_help.dart';

/// Login ke baad ek dafa: notification ki ijazat ka saaf screen (Android 13+ ka system sawal isi ke baad aata hai).
/// "Baad mein" dabane par dobara nahi aata - More > Alerts & permissions se kabhi bhi on kar sakte hain.
class NotificationPermissionScreen extends StatefulWidget {
  const NotificationPermissionScreen({super.key});

  @override
  State<NotificationPermissionScreen> createState() => _NotificationPermissionScreenState();
}

class _NotificationPermissionScreenState extends State<NotificationPermissionScreen> {
  bool _busy = false;
  bool _granted = false;
  String? _note;

  Future<void> _allow() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _note = null;
    });
    PermissionStatus? st;
    try {
      st = await Permission.notification.request();
    } catch (_) {}
    if (!mounted) return;
    if (st != null && st.isGranted) {
      setState(() {
        _busy = false;
        _granted = true;
      });
      return;
    }
    if (st != null && st.isPermanentlyDenied) {
      await openAppSettings();
      if (!mounted) return;
      setState(() {
        _busy = false;
        _note = 'Turn on Notifications in Settings, then come back.';
      });
      return;
    }
    setState(() {
      _busy = false;
      _note = 'Permission not granted. You can turn it on later from More > Alerts & permissions.';
    });
  }

  void _openBattery() {
    Navigator.of(context).pushReplacement(
      MaterialPageRoute<void>(builder: (_) => const PermissionsHelpScreen()),
    );
  }

  Widget _point(IconData icon, String text) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 7),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: kTeal, size: 22),
          const SizedBox(width: 12),
          Expanded(child: Text(text, style: const TextStyle(fontSize: 15, height: 1.35))),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(24, 20, 24, 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(
                child: SingleChildScrollView(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const SizedBox(height: 18),
                      Center(
                        child: CircleAvatar(
                          radius: 48,
                          backgroundColor: kTeal.withValues(alpha: 0.12),
                          child: Icon(_granted ? Icons.check_circle_rounded : Icons.notifications_active_rounded,
                              size: 54, color: kTeal),
                        ),
                      ),
                      const SizedBox(height: 22),
                      Text(
                        _granted ? 'Alerts are on' : 'Never miss a new order alert',
                        textAlign: TextAlign.center,
                        style: const TextStyle(fontSize: 23, fontWeight: FontWeight.w900),
                      ),
                      const SizedBox(height: 18),
                      if (!_granted) ...[
                        _point(Icons.phonelink_lock_outlined, 'Get new order alerts even when the app is closed or the screen is locked.'),
                        _point(Icons.music_note_outlined, 'A distinct new-order sound so you notice right away.'),
                        _point(Icons.touch_app_outlined, 'Tap an alert to open that order directly.'),
                      ] else ...[
                        const Text(
                          'You will now get new order alerts. One last thing: also set "Battery: Unrestricted", '
                          'otherwise some phones close the app in the background and alerts arrive late.',
                          textAlign: TextAlign.center,
                          style: TextStyle(fontSize: 15, height: 1.4),
                        ),
                      ],
                      if (_note != null) ...[
                        const SizedBox(height: 14),
                        Text(_note!,
                            textAlign: TextAlign.center,
                            style: TextStyle(color: Colors.orange.shade800, fontWeight: FontWeight.w600)),
                      ],
                    ],
                  ),
                ),
              ),
              if (!_granted) ...[
                FilledButton(
                  onPressed: _busy ? null : _allow,
                  child: Text(_busy ? 'One moment...' : 'Allow'),
                ),
                const SizedBox(height: 6),
                TextButton(
                  onPressed: _busy ? null : () => Navigator.of(context).pop(),
                  child: const Text('Later'),
                ),
              ] else ...[
                FilledButton(onPressed: _openBattery, child: const Text('View battery setting')),
                const SizedBox(height: 6),
                TextButton(onPressed: () => Navigator.of(context).pop(), child: const Text('OK')),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
