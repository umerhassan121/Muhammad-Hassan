import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../utils.dart';
import 'guest_rules.dart';

/// Guest (bina login) customer ka phone mein save data: agli baar autofill, verified OTP token, aur apne orders.
/// Sab shared_preferences mein; kuch kharab ho to khali maana jata hai (crash nahi).

/// Autofill ke liye guest ki details.
class GuestProfile {
  final String name;
  final String phone;
  final String address;
  final double? lat;
  final double? lng;

  const GuestProfile({this.name = '', this.phone = '', this.address = '', this.lat, this.lng});

  bool get isEmpty => name.isEmpty && phone.isEmpty && address.isEmpty;
}

/// Guest ke ek order ka nishan (Orders tab / tracking ke liye). Phone ya address yahan nahi rakhte.
class GuestOrderRecord {
  final String orderNo;
  final String trackToken;
  final String trackingUrl;
  final double total;
  final DateTime placedAt;

  const GuestOrderRecord({
    required this.orderNo,
    required this.trackToken,
    required this.trackingUrl,
    required this.total,
    required this.placedAt,
  });

  Map<String, dynamic> toJson() => {
        'no': orderNo,
        'tok': trackToken,
        'url': trackingUrl,
        'total': total,
        'at': placedAt.millisecondsSinceEpoch,
      };

  static GuestOrderRecord? fromJson(dynamic j) {
    if (j is! Map) return null;
    final tok = s(j['tok']);
    if (tok.isEmpty) return null;
    return GuestOrderRecord(
      orderNo: s(j['no']),
      trackToken: tok,
      trackingUrl: s(j['url']),
      total: toD(j['total']),
      placedAt: DateTime.fromMillisecondsSinceEpoch(toI(j['at']), isUtc: false),
    );
  }
}

class GuestStore {
  static const int maxOrders = 20;
  static const String _kProfile = 'guest_profile_v1';
  static const String _kOtp = 'guest_otp_v1';
  static const String _kOrders = 'guest_orders_v1';

  // ---------------------------------------------------------------- naam / phone / address

  static Future<GuestProfile> loadProfile() async {
    try {
      final p = await SharedPreferences.getInstance();
      final raw = p.getString(_kProfile);
      if (raw == null || raw.isEmpty) return const GuestProfile();
      final m = jsonDecode(raw);
      if (m is! Map) return const GuestProfile();
      final la = m['lat'];
      final lo = m['lng'];
      return GuestProfile(
        name: s(m['name']),
        phone: s(m['phone']),
        address: s(m['address']),
        lat: la is num ? la.toDouble() : null,
        lng: lo is num ? lo.toDouble() : null,
      );
    } catch (_) {
      return const GuestProfile();
    }
  }

  static Future<void> saveProfile(GuestProfile g) async {
    try {
      final p = await SharedPreferences.getInstance();
      await p.setString(_kProfile,
          jsonEncode({'name': g.name, 'phone': g.phone, 'address': g.address, 'lat': g.lat, 'lng': g.lng}));
    } catch (_) {}
  }

  // ---------------------------------------------------------------- verified OTP token

  /// Verify ke baad token + uski expiry (server `valid_minutes` batata hai) save. Token isi phone ka hai.
  static Future<void> saveOtpToken(String phone, String token, int validMinutes, {DateTime? now}) async {
    if (token.isEmpty) return;
    final until = (now ?? DateTime.now()).add(Duration(minutes: validMinutes));
    try {
      final p = await SharedPreferences.getInstance();
      await p.setString(
          _kOtp, jsonEncode({'phone': normalizeGuestPhone(phone), 'token': token, 'until': until.millisecondsSinceEpoch}));
    } catch (_) {}
  }

  /// Is phone ka token jo abhi expire nahi hua (1 minute ka margin chhor kar). Warna null.
  static Future<String?> validOtpToken(String phone, {DateTime? now}) async {
    try {
      final p = await SharedPreferences.getInstance();
      final raw = p.getString(_kOtp);
      if (raw == null || raw.isEmpty) return null;
      final m = jsonDecode(raw);
      if (m is! Map) return null;
      if (s(m['phone']) != normalizeGuestPhone(phone)) return null;
      final until = DateTime.fromMillisecondsSinceEpoch(toI(m['until']));
      if (!until.subtract(const Duration(minutes: 1)).isAfter(now ?? DateTime.now())) return null;
      final tok = s(m['token']);
      return tok.isEmpty ? null : tok;
    } catch (_) {
      return null;
    }
  }

  static Future<void> clearOtpToken() async {
    try {
      final p = await SharedPreferences.getInstance();
      await p.remove(_kOtp);
    } catch (_) {}
  }

  // ---------------------------------------------------------------- guest ke orders

  /// Naya pehle. Wahi orderNo dobara aaye to purana hat jata hai. Zyada se zyada [maxOrders].
  static Future<List<GuestOrderRecord>> loadOrders() async {
    try {
      final p = await SharedPreferences.getInstance();
      final raw = p.getString(_kOrders);
      if (raw == null || raw.isEmpty) return <GuestOrderRecord>[];
      final j = jsonDecode(raw);
      if (j is! List) return <GuestOrderRecord>[];
      return j.map(GuestOrderRecord.fromJson).whereType<GuestOrderRecord>().toList();
    } catch (_) {
      return <GuestOrderRecord>[];
    }
  }

  static Future<void> addOrder(GuestOrderRecord r) async {
    final list = await loadOrders();
    list.removeWhere((o) => o.trackToken == r.trackToken);
    list.insert(0, r);
    final keep = list.length > maxOrders ? list.sublist(0, maxOrders) : list;
    try {
      final p = await SharedPreferences.getInstance();
      await p.setString(_kOrders, jsonEncode(keep.map((o) => o.toJson()).toList()));
    } catch (_) {}
  }

  /// Account banne ke baad (Step 3): orders ab server par account mein hain.
  static Future<void> clearOrders() async {
    try {
      final p = await SharedPreferences.getInstance();
      await p.remove(_kOrders);
    } catch (_) {}
  }
}
