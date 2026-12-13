import 'dart:async';
import 'dart:typed_data';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import 'api.dart';

/// Push notification (Firebase Cloud Messaging).
///
/// App band ho / screen lock ho - bas phone mein internet (data) on ho - naya order "Ready" hote hi
/// notification aati hai. Notification Android khud dikhata hai (app chalne ki zaroorat nahi).
///
/// Agar APK Firebase config (google-services.json) ke baghair bani ho to [init] khamoshi se band ho jata hai
/// aur baqi app pehle jaisi chalti hai.
const _initSettings = InitializationSettings(android: AndroidInitializationSettings('@mipmap/ic_launcher'));

/// Server ka data-only message (act=1) -> Accept / Reject buttons wali notification.
Future<void> _showOffer(RemoteMessage m) async {
  final d = m.data;
  if (d['act'] != '1') return;
  final id = int.tryParse('${d['order_id']}');
  if (id == null) return;
  await FlutterLocalNotificationsPlugin().show(
    id,
    '${d['title']}',
    '${d['body']}',
    const NotificationDetails(
      android: AndroidNotificationDetails(
        Push.channelId,
        'Naye orders',
        importance: Importance.max,
        priority: Priority.max,
        playSound: true,
        sound: RawResourceAndroidNotificationSound('new_order'),
        enableVibration: true,
        category: AndroidNotificationCategory.call,
        visibility: NotificationVisibility.public,
        timeoutAfter: 300000, // 5 minute baad purana offer hat jaye
        actions: [
          AndroidNotificationAction('accept', 'Accept', showsUserInterface: true),
          AndroidNotificationAction('decline', 'Reject', showsUserInterface: true),
        ],
      ),
    ),
    payload: '$id',
  );
}

/// App band / background mein ho to Android isay alag chalata hai.
@pragma('vm:entry-point')
Future<void> _onBackground(RemoteMessage m) async {
  // Server ab 'notification' wala message bhejta hai: app background / band ho to Android khud awaaz ke saath
  // dikhata hai. Yahan dobara banayen to double notification aati hai.
  if (m.notification != null) return;
  await FlutterLocalNotificationsPlugin().initialize(_initSettings);
  await _showOffer(m);
}

class Push {
  /// Server (rider_push.py ALERT_CHANNEL_ID) isi channel id par bhejta hai. High importance = awaaz + screen par popup.
  /// 'v2': purane 'new_orders' channel ki awaaz / importance Android badalne nahi deta (phone par khamosh reh sakta hai),
  /// is liye naya channel - nayi awaaz (res/raw/new_order.wav, tool/patch_notification.py lagata hai).
  static const String channelId = 'new_orders_v2';

  static bool _ready = false;
  static bool _started = false;
  static bool _registered = false;
  static bool _openPending = false;
  static String? token;

  /// App khuli ho aur push aaye: orders foran refresh karo.
  static VoidCallback? onMessage;

  /// Notification par tap: Orders > Naye tab kholo.
  static VoidCallback? onOpen;

  static final List<StreamSubscription<dynamic>> _subs = [];

  /// Notification ka Accept / Reject button.
  static void Function(String action, int orderId)? onAction;
  static (String, int)? _pendingAction;

  static void _onResponse(NotificationResponse r) {
    final action = r.actionId;
    final id = int.tryParse(r.payload ?? '');
    if (action == null || action.isEmpty || id == null) {
      _opened();
    } else if (onAction != null) {
      onAction!(action, id);
    } else {
      _pendingAction = (action, id); // app abhi khul rahi hai
    }
  }

  static (String, int)? takePendingAction() {
    final v = _pendingAction;
    _pendingAction = null;
    return v;
  }

  /// main() mein ek dafa. Firebase na ho to push band, app chalti rahe.
  static Future<void> init() async {
    try {
      await Firebase.initializeApp();
      _ready = true;
    } catch (e) {
      debugPrint('Push band (Firebase config nahi): $e');
      return;
    }
    try {
      final plugin = FlutterLocalNotificationsPlugin();
      await plugin.initialize(_initSettings, onDidReceiveNotificationResponse: _onResponse);
      FirebaseMessaging.onBackgroundMessage(_onBackground);
      final launch = await plugin.getNotificationAppLaunchDetails();
      final response = launch?.notificationResponse;
      if (launch?.didNotificationLaunchApp == true && response != null) _onResponse(response);
      await plugin
          .resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()
          ?.createNotificationChannel(AndroidNotificationChannel(
            channelId,
            'Naye orders',
            description: 'Naya order tayyar hone par alert (alag awaaz)',
            importance: Importance.max,
            playSound: true,
            sound: const RawResourceAndroidNotificationSound('new_order'),
            enableVibration: true,
            vibrationPattern: Int64List.fromList([0, 500, 250, 500, 250, 800]),
          ));
    } catch (e) {
      debugPrint('Push channel nahi bana: $e');
    }
  }

  /// Login ke baad (RiderShell se). Bar bar call karna theek hai.
  static Future<void> start() async {
    if (!_ready || _started) return;
    _started = true;
    try {
      // Android 13+: notification ki ijazat ka sawal
      await FirebaseMessaging.instance.requestPermission(alert: true, badge: true, sound: true);
      token = await FirebaseMessaging.instance.getToken();
      _registered = false;
      await ensureRegistered();
      _subs.add(FirebaseMessaging.instance.onTokenRefresh.listen((t) {
        token = t;
        _registered = false;
        ensureRegistered();
      }));
      _subs.add(FirebaseMessaging.onMessage.listen((m) {
        unawaited(_showOffer(m));
        onMessage?.call();
      }));
      _subs.add(FirebaseMessaging.onMessageOpenedApp.listen((_) => _opened()));
      final first = await FirebaseMessaging.instance.getInitialMessage(); // app notification se khuli
      if (first != null) _opened();
    } catch (e) {
      _started = false;
      debugPrint('Push start nahi hua: $e');
    }
  }

  /// Token server par jaye (net na ho to agli dafa dobara koshish - AppState.refresh se).
  static Future<void> ensureRegistered() async {
    final t = token;
    if (!_ready || t == null || _registered || Api.token == null) return;
    try {
      await Api.registerPushToken(t);
      _registered = true;
    } catch (_) {
      // agli refresh par dobara
    }
  }

  static void _opened() {
    final cb = onOpen;
    if (cb != null) {
      cb();
    } else {
      _openPending = true;
    }
  }

  /// Shell bante hi: tap pehle ho chuka ho to true.
  static bool takePendingOpen() {
    final v = _openPending;
    _openPending = false;
    return v;
  }

  /// App khulte hi (ya wapas aate hi) tray ki purani push notifications hata do, jaise professional apps karti hain.
  /// Android par yeh is app ki FCM notifications bhi hata deta hai. Kuch na ho to chupchap guzar jata hai.
  static Future<void> clearDelivered() async {
    try {
      await FlutterLocalNotificationsPlugin().cancelAll();
    } catch (e) {
      debugPrint('Could not clear notifications: $e');
    }
  }

  /// Tray / icon badge sahi rakho: sirf wahi order notifications rahen jo ab bhi kaam ki hon.
  /// [liveOrderIds] = ab available offers + rider ke apne active orders. Jo order kisi aur ne le liya / cancel /
  /// deliver ho gaya, us ki purani notification hata do (warna icon par ginti jhooti rehti hai).
  static Future<void> syncTray(Iterable<int> liveOrderIds) async {
    try {
      final plugin = FlutterLocalNotificationsPlugin();
      final android = plugin.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();
      final active = await android?.getActiveNotifications() ?? const <ActiveNotification>[];
      final live = liveOrderIds.toSet();
      for (final n in active) {
        if (n.channelId != channelId) continue; // tracking wali notification ko haath nahi lagana
        final tag = n.tag;
        final oid = (tag != null && tag.startsWith('order-')) ? int.tryParse(tag.substring(6)) : n.id;
        if (oid == null || live.contains(oid)) continue;
        await plugin.cancel(n.id ?? 0, tag: tag);
      }
    } catch (e) {
      debugPrint('Could not sync notifications: $e');
    }
  }

  /// Logout par: is phone ko push band. Purana token server se Api.logout(pushToken:) hata deta hai.
  static Future<void> stop() async {
    for (final s in _subs) {
      await s.cancel();
    }
    _subs.clear();
    _started = false;
    _registered = false;
    token = null;
    if (!_ready) return;
    try {
      await FirebaseMessaging.instance.deleteToken();
    } catch (_) {}
  }
}
