import 'dart:math' show Random;

/// Guest checkout ke chhote pure (bina network / UI) qaide: phone check, idempotency key, error ke paigham.
/// Alag file mein hain taake unit test aasani se likhe ja sakein.

/// Server jaisa Pakistani mobile: 03XXXXXXXXX, 923XXXXXXXXX, +923XXXXXXXXX (space / '-' chalte hain).
bool isValidGuestPhone(String input) =>
    RegExp(r'^(\+92|92|0)?3\d{9}$').hasMatch(input.replaceAll(' ', '').replaceAll('-', ''));

/// Server jaisa +923XXXXXXXXX (OTP token isi phone se jura hota hai).
String normalizeGuestPhone(String input) {
  var p = input.replaceAll(' ', '').replaceAll('-', '').replaceAll('+', '');
  if (p.startsWith('92')) {
    p = p.substring(2);
  } else if (p.startsWith('0')) {
    p = p.substring(1);
  }
  return '+92$p';
}

/// Order ki key (server: 8-64 akshar / ginti). 32 hex akshar.
String newGuestKey([Random? random]) {
  final r = random ?? Random.secure();
  final b = StringBuffer();
  for (var i = 0; i < 16; i++) {
    b.write(r.nextInt(256).toRadixString(16).padLeft(2, '0'));
  }
  return b.toString();
}

/// Order ki "niyat" ka nishan: naam / phone / address / delivery / items mein se kuch badle to nishan badal jata hai,
/// aur nayi idempotency key banti hai. Net toot'ne par wahi nishan = wahi key = dobara order nahi banta.
String guestIntentSignature({
  required String name,
  required String phone,
  required String address,
  required String deliveryType,
  required List<Map<String, dynamic>> items,
  double? lat,
  double? lng,
}) {
  final lines = items.map((i) => '${i['product_id']}x${i['quantity']}').join(',');
  return [name.trim(), normalizeGuestPhone(phone), address.trim(), deliveryType, lines, lat ?? '', lng ?? ''].join('|');
}

/// Server ke error `code` ka saaf paigham. `fallback` = server ka apna paigham (unknown code par wahi dikhta hai).
String guestErrorMessage(String code, String fallback) {
  switch (code) {
    case 'phone_registered':
      return 'This phone number already has an account. Please log in to place your order.';
    case 'blocked':
      return 'Orders from this number are not allowed right now. Please call the shop.';
    case 'guest_disabled':
      return 'Ordering without an account is not available right now. Please log in.';
    case 'guest_limit':
      return 'This order is too large to place without an account. Please log in or call the shop.';
    case 'rate_limited':
      return 'Too many attempts. Please try again in a little while, or call the shop.';
    case 'out_of_stock':
      return 'Some items just went out of stock. Please check your cart and try again.';
    case 'cart_invalid':
      return 'Something in your cart is no longer available. Please check your cart and try again.';
    case 'otp_unavailable':
      return 'OTP is not available right now. Please call the shop to place your order.';
    case 'otp_send_failed':
      return 'We could not send the OTP on WhatsApp. Check your number and try again.';
    case 'otp_limit':
      return 'Too many OTP requests. Please try again in 15 minutes.';
    case 'bad_code':
      return 'That OTP is not correct. Check the code and try again.';
    case 'wait':
      return 'Please wait a moment before asking for a new OTP.';
    case 'price_changed':
      return 'Prices have changed. Please check the new total and order again.';
    case 'name':
      return 'Enter your name (at least 3 letters).';
    case 'phone':
      return 'Enter a valid phone number (03XXXXXXXXX).';
    case 'address':
      return 'Enter your full delivery address (area, building, landmark).';
    case 'no_warehouse':
      return 'Your order cannot be placed right now. Please try again in a little while.';
    default:
      return fallback.isEmpty ? 'Something went wrong. Please try again.' : fallback;
  }
}

/// Is code par order "pending" hi hai? (Server ne saaf mana kiya = order nahi bana, naya intent.)
/// Net / 5xx par order shayad ban chuka ho: wahi key rakhni hai.
bool guestErrorIsDefinitive(String code, int status) {
  if (code == 'network') return false;
  return status < 500;
}

/// Tracking ke error ka saaf paigham: 404 = link ghalat ya 60 din baad expire.
String guestTrackErrorMessage(int status, String code, String fallback) {
  if (status == 404) return 'This tracking link is no longer valid.';
  if (status == 429) return 'Too many requests. Please wait a moment.';
  if (code == 'network') return fallback.isEmpty ? 'No internet connection.' : fallback;
  return fallback.isEmpty ? 'Could not load your order. Please try again.' : fallback;
}
