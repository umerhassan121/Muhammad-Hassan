import 'dart:math' show Random;

import 'package:flutter_test/flutter_test.dart';
import 'package:kconn_customer/models/checkout.dart';
import 'package:kconn_customer/services/guest_rules.dart';

void main() {
  group('phone', () {
    test('valid Pakistani numbers', () {
      expect(isValidGuestPhone('03451234567'), isTrue);
      expect(isValidGuestPhone('+923451234567'), isTrue);
      expect(isValidGuestPhone('923451234567'), isTrue);
      expect(isValidGuestPhone('0345 123-4567'), isTrue);
    });
    test('invalid numbers', () {
      expect(isValidGuestPhone('123'), isFalse);
      expect(isValidGuestPhone('02451234567'), isFalse);
      expect(isValidGuestPhone(''), isFalse);
      expect(isValidGuestPhone('0345123456'), isFalse);
    });
    test('normalize matches the server (+923XXXXXXXXX)', () {
      expect(normalizeGuestPhone('03451234567'), '+923451234567');
      expect(normalizeGuestPhone('+92 345 1234567'), '+923451234567');
      expect(normalizeGuestPhone('923451234567'), '+923451234567');
    });
  });

  group('idempotency key', () {
    test('is 32 hex chars and fits the server rule (8-64)', () {
      final k = newGuestKey(Random(1));
      expect(k.length, 32);
      expect(RegExp(r'^[0-9a-f]+$').hasMatch(k), isTrue);
    });
    test('signature changes when the order intent changes', () {
      final items = <Map<String, dynamic>>[
        {'product_id': 1, 'quantity': 2}
      ];
      String sig({String name = 'Ali Khan', String delivery = 'standard', List<Map<String, dynamic>>? it}) =>
          guestIntentSignature(
              name: name,
              phone: '03451234567',
              address: 'House 5, Gulshan, Karachi',
              deliveryType: delivery,
              items: it ?? items);
      expect(sig(), sig()); // wahi niyat = wahi nishan = wahi key
      expect(sig(), isNot(sig(name: 'Ali')));
      expect(sig(), isNot(sig(delivery: 'pickup')));
      expect(
          sig(),
          isNot(sig(it: <Map<String, dynamic>>[
            {'product_id': 1, 'quantity': 3}
          ])));
    });
    test('same phone typed differently is the same intent', () {
      String sig(String phone) => guestIntentSignature(
          name: 'Ali Khan', phone: phone, address: 'House 5, Gulshan', deliveryType: 'standard', items: const []);
      expect(sig('03451234567'), sig('+92 345 1234567'));
    });
  });

  group('error messages', () {
    test('every code from the PDF has a clear message', () {
      const codes = [
        'phone_registered', 'blocked', 'guest_limit', 'rate_limited', 'out_of_stock', 'price_changed',
        'cart_invalid', 'otp_unavailable', 'otp_send_failed', 'bad_code', 'wait', 'guest_disabled',
      ];
      for (final c in codes) {
        final m = guestErrorMessage(c, 'server text');
        expect(m, isNot('server text'), reason: c);
        expect(m.isNotEmpty, isTrue, reason: c);
      }
    });
    test('specific wording', () {
      expect(guestErrorMessage('phone_registered', ''), contains('log in'));
      expect(guestErrorMessage('blocked', ''), contains('call the shop'));
    });
    test('unknown code falls back to the server text, or a generic one', () {
      expect(guestErrorMessage('something_new', 'Server says hi'), 'Server says hi');
      expect(guestErrorMessage('something_new', ''), isNotEmpty);
    });
    test('network / 5xx keep the key, server refusals do not', () {
      expect(guestErrorIsDefinitive('network', 0), isFalse);
      expect(guestErrorIsDefinitive('error', 502), isFalse);
      expect(guestErrorIsDefinitive('out_of_stock', 409), isTrue);
      expect(guestErrorIsDefinitive('price_changed', 409), isTrue);
    });
  });

  group('server responses', () {
    test('GuestPlaceResult parses the order response', () {
      final r = GuestPlaceResult.fromJson({
        'ok': true,
        'duplicate': false,
        'order': {'id': 7, 'order_no': 'SO-7', 'total': '1250.00', 'items_count': 2, 'payment_method': 'cod'},
        'tracking_url': 'https://x.test/shop/track/g/abc/',
        'track_token': 'abc',
        'confirmation_call': true,
      });
      expect(r.order.orderNo, 'SO-7');
      expect(r.order.total, 1250.0);
      expect(r.trackToken, 'abc');
      expect(r.confirmationCall, isTrue);
      expect(r.duplicate, isFalse);
    });
    test('missing fields do not crash', () {
      final r = GuestPlaceResult.fromJson({});
      expect(r.order.orderNo, '');
      expect(r.confirmationCall, isFalse);
    });
    test('OTP results', () {
      final s = GuestOtpSendResult.fromJson({'ok': true, 'expires_in': 300, 'resend_after': 60});
      expect(s.resendAfter, 60);
      final v = GuestOtpVerifyResult.fromJson({'otp_token': 't', 'valid_minutes': 30});
      expect(v.otpToken, 't');
      expect(v.validMinutes, 30);
    });
  });
}
