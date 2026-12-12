import 'package:flutter_test/flutter_test.dart';
import 'package:kconn_customer/models/guest_track.dart';
import 'package:kconn_customer/services/guest_rules.dart';

Map<String, dynamic> payload({String stage = 'on_way', bool active = true, Map<String, dynamic>? rider}) => {
      'ok': true,
      'order_no': 'SO-7',
      'status': 'processing',
      'stage': stage,
      'stage_label': 'Rider on the way',
      'timeline': [
        {'key': 'placed', 'label': 'Order received', 'time': '2026-01-01T10:00:00Z', 'done': true, 'current': false},
        {'key': 'on_way', 'label': 'Rider on the way', 'time': null, 'done': true, 'current': true},
        {'key': 'delivered', 'label': 'Delivered', 'time': null, 'done': false, 'current': false},
      ],
      'current_step': 1,
      'active': active,
      'eta': '20-30 min',
      'store': {'name': 'Khan Mart'},
      'rider': rider,
      'items_count': 3,
      'total': '1250.00',
      'currency': 'Rs',
      'payment_method': 'cod',
    };

void main() {
  group('GuestTrackData', () {
    test('parses a full response', () {
      final t = GuestTrackData.fromJson(payload(rider: {'name': 'Bilal', 'phone': '03001234567'}));
      expect(t.orderNo, 'SO-7');
      expect(t.stageLabel, 'Rider on the way');
      expect(t.timeline.length, 3);
      expect(t.timeline[1].current, isTrue);
      expect(t.active, isTrue);
      expect(t.eta, '20-30 min');
      expect(t.storeName, 'Khan Mart');
      expect(t.hasRider, isTrue);
      expect(t.riderName, 'Bilal');
      expect(t.riderPhone, '03001234567');
      expect(t.itemsCount, 3);
      expect(t.total, 1250.0);
    });
    test('no rider = no call button (phone empty)', () {
      final t = GuestTrackData.fromJson(payload(stage: 'accepted'));
      expect(t.hasRider, isFalse);
      expect(t.riderPhone, '');
    });
    test('rider without phone (not on the way yet)', () {
      final t = GuestTrackData.fromJson(payload(rider: {'name': 'Bilal', 'phone': ''}));
      expect(t.hasRider, isTrue);
      expect(t.riderPhone, isEmpty);
    });
    test('delivered / inactive stops polling (active false)', () {
      final t = GuestTrackData.fromJson(payload(stage: 'delivered', active: false));
      expect(t.active, isFalse);
      expect(t.ended, isFalse);
    });
    test('cancelled / rejected are marked as ended', () {
      expect(GuestTrackData.fromJson(payload(stage: 'cancelled', active: false)).ended, isTrue);
      expect(GuestTrackData.fromJson(payload(stage: 'rejected', active: false)).ended, isTrue);
    });
    test('empty or broken json does not crash', () {
      final t = GuestTrackData.fromJson({});
      expect(t.orderNo, '');
      expect(t.timeline, isEmpty);
      expect(t.active, isFalse);
      expect(t.total, 0);
      final u = GuestTrackData.fromJson({'timeline': 'x', 'store': 5, 'rider': 'y'});
      expect(u.storeName, '');
      expect(u.hasRider, isFalse);
    });
  });

  group('guestTrackErrorMessage', () {
    test('404 = link no longer valid', () {
      expect(guestTrackErrorMessage(404, 'not_found', 'This tracking link is not valid or has expired.'),
          'This tracking link is no longer valid.');
    });
    test('429 asks to wait', () {
      expect(guestTrackErrorMessage(429, 'rate_limited', ''), contains('wait'));
    });
    test('network keeps the message, others fall back', () {
      expect(guestTrackErrorMessage(0, 'network', 'Check your internet.'), 'Check your internet.');
      expect(guestTrackErrorMessage(500, 'error', ''), isNotEmpty);
    });
  });
}
