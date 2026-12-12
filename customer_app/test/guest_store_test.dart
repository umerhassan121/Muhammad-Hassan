import 'package:flutter_test/flutter_test.dart';
import 'package:kconn_customer/services/guest_store.dart';
import 'package:shared_preferences/shared_preferences.dart';

GuestOrderRecord rec(String no, String tok, {double total = 500}) => GuestOrderRecord(
    orderNo: no, trackToken: tok, trackingUrl: 'https://x.test/shop/track/g/$tok/', total: total, placedAt: DateTime(2026, 1, 1));

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  group('profile (autofill)', () {
    test('empty by default', () async {
      expect((await GuestStore.loadProfile()).isEmpty, isTrue);
    });
    test('save and load', () async {
      await GuestStore.saveProfile(
          const GuestProfile(name: 'Ali Khan', phone: '03451234567', address: 'House 5, Gulshan', lat: 24.86, lng: 67.01));
      final g = await GuestStore.loadProfile();
      expect(g.name, 'Ali Khan');
      expect(g.phone, '03451234567');
      expect(g.lat, 24.86);
      expect(g.lng, 67.01);
    });
    test('corrupt data is treated as empty', () async {
      SharedPreferences.setMockInitialValues({'guest_profile_v1': '{not json'});
      expect((await GuestStore.loadProfile()).isEmpty, isTrue);
    });
  });

  group('otp token', () {
    final t0 = DateTime(2026, 1, 1, 12, 0);
    test('valid before expiry, for the same phone only', () async {
      await GuestStore.saveOtpToken('03451234567', 'tok', 30, now: t0);
      expect(await GuestStore.validOtpToken('+92 345 1234567', now: t0.add(const Duration(minutes: 10))), 'tok');
      expect(await GuestStore.validOtpToken('03009999999', now: t0.add(const Duration(minutes: 10))), isNull);
    });
    test('expired token is not returned (1 minute margin)', () async {
      await GuestStore.saveOtpToken('03451234567', 'tok', 30, now: t0);
      expect(await GuestStore.validOtpToken('03451234567', now: t0.add(const Duration(minutes: 29, seconds: 30))), isNull);
      expect(await GuestStore.validOtpToken('03451234567', now: t0.add(const Duration(minutes: 31))), isNull);
    });
    test('clear removes it', () async {
      await GuestStore.saveOtpToken('03451234567', 'tok', 30, now: t0);
      await GuestStore.clearOtpToken();
      expect(await GuestStore.validOtpToken('03451234567', now: t0), isNull);
    });
  });

  group('guest orders', () {
    test('newest first, no phone / address stored', () async {
      await GuestStore.addOrder(rec('SO-1', 'a'));
      await GuestStore.addOrder(rec('SO-2', 'b'));
      final l = await GuestStore.loadOrders();
      expect(l.map((o) => o.orderNo).toList(), ['SO-2', 'SO-1']);
      final p = await SharedPreferences.getInstance();
      final raw = p.getString('guest_orders_v1') ?? '';
      expect(raw.contains('03451234567'), isFalse);
    });
    test('same tracking token is not duplicated', () async {
      await GuestStore.addOrder(rec('SO-1', 'a', total: 100));
      await GuestStore.addOrder(rec('SO-1', 'a', total: 200));
      final l = await GuestStore.loadOrders();
      expect(l.length, 1);
      expect(l.first.total, 200);
    });
    test('keeps at most 20', () async {
      for (var i = 0; i < 25; i++) {
        await GuestStore.addOrder(rec('SO-$i', 'tok$i'));
      }
      final l = await GuestStore.loadOrders();
      expect(l.length, GuestStore.maxOrders);
      expect(l.first.orderNo, 'SO-24');
    });
    test('clearOrders empties the list', () async {
      await GuestStore.addOrder(rec('SO-1', 'a'));
      await GuestStore.clearOrders();
      expect(await GuestStore.loadOrders(), isEmpty);
    });
    test('a record without a token is ignored on load', () async {
      SharedPreferences.setMockInitialValues({
        'guest_orders_v1': '[{"no":"SO-9","tok":"","url":"","total":1,"at":0},{"no":"SO-8","tok":"z","url":"","total":2,"at":0}]'
      });
      final l = await GuestStore.loadOrders();
      expect(l.map((o) => o.orderNo).toList(), ['SO-8']);
    });
  });
}
