import 'dart:async';

import 'package:geolocator/geolocator.dart';
import 'package:permission_handler/permission_handler.dart';

import 'api.dart';
import 'location_hub.dart';

/// Background GPS: Android "foreground service" (notification ke saath) chalata hai,
/// is liye app minimize / screen lock par bhi location jati rehti hai.
class Tracker {
  static StreamSubscription<Position>? _sub;
  static DateTime _last = DateTime.fromMillisecondsSinceEpoch(0);
  static double? _lastLat;
  static double? _lastLng;

  static bool get running => _sub != null;

  /// null = sab theek, warna rider ko dikhane wala message.
  static Future<String?> ensurePermissions() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      return 'Phone ki Location (GPS) on karein';
    }
    var p = await Geolocator.checkPermission();
    if (p == LocationPermission.denied) {
      p = await Geolocator.requestPermission();
    }
    if (p == LocationPermission.denied || p == LocationPermission.deniedForever) {
      return 'Location ki ijazat dein: Settings > Apps > 88 Riders > Permissions > Location';
    }
    // "Allow all the time" - app band/minimize hone par bhi location ke liye
    if (!await Permission.locationAlways.isGranted) {
      await Permission.locationAlways.request();
    }
    await Permission.notification.request();
    if (!await Permission.ignoreBatteryOptimizations.isGranted) {
      await Permission.ignoreBatteryOptimizations.request();
    }
    return null;
  }

  static Future<void> start() async {
    if (_sub != null) return;
    final settings = AndroidSettings(
      accuracy: LocationAccuracy.high,
      distanceFilter: 0,
      intervalDuration: const Duration(seconds: 10),
      foregroundNotificationConfig: ForegroundNotificationConfig(
        notificationTitle: 'Delivery tracking chal rahi hai',
        notificationText: 'Order deliver hote hi ye khud hat jayegi',
        enableWakeLock: true,
        // false: Android 14+ par rider swipe karke hata sakta hai (tracking phir bhi chalti rehti hai)
        setOngoing: false,
      ),
    );
    _sub = Geolocator.getPositionStream(locationSettings: settings).listen(_onPos, onError: (_) {});
  }

  static Future<void> stop() async {
    await _sub?.cancel();
    _sub = null;
    _lastLat = null;
    _lastLng = null;
  }

  /// NaN / inf / ulta number ko `fallback` mein badlo (JSON mein NaN bhejna poori request tor deta hai).
  static double _num(double v, double fallback, {double? min}) {
    if (v.isNaN || v.isInfinite) return fallback;
    if (min != null && v < min) return fallback;
    return v;
  }

  static void _onPos(Position p) {
    LocationHub.push(p); // map ko har update par (server throttle se alag)
    final now = DateTime.now();
    final speed = _num(p.speed, 0, min: 0);
    final gap = now.difference(_last).inSeconds;
    // Chalte waqt ~8s; ruka ho to battery / data bachane ke liye ~30s (jagah badle to foran)
    final moving = speed >= 1.0;
    final moved = (_lastLat == null || _lastLng == null)
        ? double.infinity
        : Geolocator.distanceBetween(_lastLat!, _lastLng!, p.latitude, p.longitude);
    if (gap < 8) return;
    if (!moving && moved < 20 && gap < 30) return;
    _last = now;
    _lastLat = p.latitude;
    _lastLng = p.longitude;
    // `at`: phone ne point kab li (server purani / der se aayi point ko naye par overwrite nahi karta)
    final DateTime? stamp = p.timestamp;
    final at = ((stamp ?? now).millisecondsSinceEpoch / 1000).round();
    Api.sendLocation(p.latitude, p.longitude, _num(p.accuracy, 0, min: 0), speed, _num(p.heading, -1, min: 0), at: at)
        .catchError((_) {});
  }
}
