import '../utils.dart';
import 'orders.dart';

/// `GET /api/customer/guest/track/<token>/` ka jawab (bina login tracking). Sab fields safe parse hote hain.
/// Server sirf zaroori cheezen deta hai: phone / address nahi. Rider ka phone sirf raste mein.
class GuestTrackData {
  final String orderNo;
  final String status;
  final String stage; // placed / accepted / ready / rider_assigned / on_way / delivered / cancelled / rejected
  final String stageLabel;
  final List<OrderTimelineStep> timeline;
  final bool active;
  final String eta;
  final String storeName;
  final String riderName;
  final String riderPhone;
  final int itemsCount;
  final double total;

  const GuestTrackData({
    required this.orderNo,
    required this.status,
    required this.stage,
    required this.stageLabel,
    required this.timeline,
    required this.active,
    required this.eta,
    required this.storeName,
    required this.riderName,
    required this.riderPhone,
    required this.itemsCount,
    required this.total,
  });

  factory GuestTrackData.fromJson(Map<String, dynamic> j) {
    final rider = j['rider'];
    final store = j['store'];
    return GuestTrackData(
      orderNo: s(j['order_no']),
      status: s(j['status']),
      stage: s(j['stage']),
      stageLabel: s(j['stage_label']),
      timeline: listOfMaps(j['timeline']).map(OrderTimelineStep.fromJson).toList(),
      active: toB(j['active']),
      eta: s(j['eta']),
      storeName: store is Map ? s(store['name']) : '',
      riderName: rider is Map ? s(rider['name']) : '',
      riderPhone: rider is Map ? s(rider['phone']) : '',
      itemsCount: toI(j['items_count']),
      total: toD(j['total']),
    );
  }

  bool get hasRider => riderName.isNotEmpty;

  /// Cancel / reject: timeline ka aakhri qadam laal.
  bool get ended => stage == 'cancelled' || stage == 'rejected';
}
