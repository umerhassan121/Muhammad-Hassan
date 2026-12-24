import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

/// Adhure bill ka draft (sirf is phone par, har vendor ka alag).
class Draft {
  static Future<Map<String, dynamic>?> read(String key) async {
    try {
      final p = await SharedPreferences.getInstance();
      final text = p.getString(key);
      return text == null ? null : Map<String, dynamic>.from(jsonDecode(text) as Map);
    } catch (_) {
      return null;
    }
  }

  /// null = draft mita do.
  static Future<void> write(String key, Map<String, dynamic>? data) async {
    try {
      final text = data == null ? null : jsonEncode(data);
      final p = await SharedPreferences.getInstance();
      if (text == null) {
        await p.remove(key);
      } else {
        await p.setString(key, text);
      }
    } catch (_) {}
  }
}
