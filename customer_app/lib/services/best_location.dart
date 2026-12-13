import 'dart:async';

import 'package:geolocator/geolocator.dart';

/// Pehli (aksar mota andaza) reading lene ke bajaye kuch second sab se sahi reading ka intezar.
Future<Position> bestPosition() async {
  Position? best;
  final clock = Stopwatch()..start();
  try {
    final stream = Geolocator.getPositionStream(
      locationSettings: const LocationSettings(accuracy: LocationAccuracy.best),
    ).timeout(const Duration(seconds: 12));
    await for (final p in stream) {
      if (best == null || p.accuracy < best.accuracy) best = p;
      if (p.accuracy <= 25 || clock.elapsed.inSeconds >= 12) break;
    }
  } on TimeoutException {
    // jo best mili wahi
  }
  return best ??
      await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(accuracy: LocationAccuracy.high, timeLimit: Duration(seconds: 15)),
      );
}
