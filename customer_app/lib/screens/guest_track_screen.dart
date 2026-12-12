import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:share_plus/share_plus.dart';

import '../models/guest_track.dart';
import '../services/api.dart';
import '../services/app_state.dart';
import '../services/guest_rules.dart';
import '../services/guest_store.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/content_width.dart';
import '../widgets/notice_card.dart';
import '../widgets/order_steps.dart';
import '../widgets/app_card.dart';
import '../l10n/strings.dart';

/// Bina login order ki tracking: timeline, status, andaza waqt, store, rider (naam + "Call rider" jab server phone de),
/// total aur Cash on Delivery. Server: GET /api/customer/guest/track/<token>/.
/// - Har 15 second mein taza, jab tak order `active` hai. Screen band hote hi timer band.
/// - Net na ho to purana data + "offline" ka nishan.
/// - 404 (link ghalat / 60 din baad expire): saaf paigham, polling band.
/// - Guest ko push nahi aati: update sirf tab jab ye screen khuli ho.
class GuestTrackScreen extends StatefulWidget {
  final GuestOrderRecord order;
  const GuestTrackScreen({super.key, required this.order});

  @override
  State<GuestTrackScreen> createState() => _GuestTrackScreenState();
}

class _GuestTrackScreenState extends State<GuestTrackScreen> {
  static const Duration _every = Duration(seconds: 15);

  GuestTrackData? _t;
  String? _error;
  bool _expired = false; // 404: link ab valid nahi
  bool _loading = true;
  bool _offline = false; // taza data nahi aa saka, purana dikh raha hai
  bool _ended = false; // order khatam (active false): polling band
  Timer? _timer;
  int _seq = 0;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  void _schedule() {
    _timer?.cancel();
    if (_ended || _expired) return;
    _timer = Timer(_every, () {
      if (mounted) _load(silent: true);
    });
  }

  Future<void> _load({bool silent = false}) async {
    final seq = ++_seq;
    if (!silent) {
      setState(() {
        _loading = true;
        _error = null;
      });
    }
    try {
      final t = await Api.guestTrack(widget.order.trackToken);
      if (!mounted || seq != _seq) return;
      setState(() {
        _t = t;
        _error = null;
        _offline = false;
        _loading = false;
        _ended = !t.active;
      });
    } on ApiException catch (e) {
      if (!mounted || seq != _seq) return;
      setState(() {
        _loading = false;
        if (e.status == 404) {
          _expired = true;
          _error = guestTrackErrorMessage(404, e.code, e.message);
        } else if (e.isNetwork) {
          _offline = true; // purana data (agar hai) dikhta rahe
          if (_t == null) _error = guestTrackErrorMessage(e.status, e.code, e.message);
        } else {
          if (_t == null) _error = guestTrackErrorMessage(e.status, e.code, e.message);
        }
      });
    } catch (_) {
      if (!mounted || seq != _seq) return;
      setState(() {
        _loading = false;
        _offline = true;
        if (_t == null) _error = trx('Could not load your order. Please try again.');
      });
    }
    if (mounted && seq == _seq) _schedule();
  }

  Future<void> _call(String phone) async {
    final ok = await openUrl('tel:$phone');
    if (!ok && mounted) AppScope.read(context).say('Could not call. Number: $phone');
  }

  /// Tracking link bhejo (share sheet). Chal na sake to link copy ho jata hai.
  Future<void> _share() async {
    final url = widget.order.trackingUrl;
    if (url.isEmpty) return;
    try {
      await Share.share('Track my order #${widget.order.orderNo}: $url');
    } catch (_) {
      await Clipboard.setData(ClipboardData(text: url));
      if (mounted) AppScope.read(context).say(trx('Tracking link copied.'));
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = _t;
    final no = t?.orderNo.isNotEmpty == true ? t!.orderNo : widget.order.orderNo;
    return Scaffold(
      appBar: AppBar(
        title: Text(no.isEmpty ? trx('Your order') : trx('Order #{0}', [no])),
        actions: [
          if (widget.order.trackingUrl.isNotEmpty)
            IconButton(tooltip: trx('Share tracking link'), onPressed: _share, icon: const Icon(Icons.share_outlined)),
        ],
      ),
      body: SafeArea(child: _body(t)),
    );
  }

  Widget _body(GuestTrackData? t) {
    if (t == null && _loading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (t == null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(_expired ? Icons.link_off_rounded : Icons.wifi_off_rounded, size: 48, color: kMuted),
              const SizedBox(height: 12),
              Text(_error ?? trx('Could not load your order.'), textAlign: TextAlign.center, style: const TextStyle(color: kMuted)),
              const SizedBox(height: 16),
              if (_expired)
                OutlinedButton(onPressed: () => Navigator.of(context).maybePop(), child: Text(trx('Back')))
              else
                FilledButton(onPressed: _load, child: Text(trx('Try again'))),
            ],
          ),
        ),
      );
    }
    return RefreshIndicator(
      onRefresh: () => _load(silent: true),
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
        children: [
          ContentWidth(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (_expired)
                  const Padding(
                    padding: EdgeInsets.only(bottom: 10),
                    child: NoticeCard(
                        text: 'This tracking link is no longer valid. The last status we saw is shown below.',
                        level: NoticeLevel.warn),
                  )
                else if (_offline)
                  const Padding(
                    padding: EdgeInsets.only(bottom: 10),
                    child: NoticeCard(
                        text: 'Offline - showing the last status we saw. It will refresh when you are back online.',
                        level: NoticeLevel.warn,
                        icon: Icons.wifi_off_rounded),
                  ),
                _statusCard(t),
                const SizedBox(height: 10),
                _timelineCard(t),
                if (t.hasRider) ...[const SizedBox(height: 10), _riderCard(t)],
                const SizedBox(height: 10),
                _summaryCard(t),
                const SizedBox(height: 10),
                if (widget.order.trackingUrl.isNotEmpty)
                  OutlinedButton.icon(
                    onPressed: _share,
                    icon: const Icon(Icons.share_outlined),
                    label: Text(trx('Share tracking link')),
                  ),
                if (t.active)
                  Padding(
                    padding: EdgeInsets.only(top: 12),
                    child: Text(trx('This screen refreshes automatically. Keep it open to see updates.'),
                        textAlign: TextAlign.center, style: TextStyle(color: kMuted, fontSize: 12.5)),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _statusCard(GuestTrackData t) {
    final bad = t.ended;
    return AppCard(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            CircleAvatar(
              radius: 24,
              backgroundColor: bad ? kDangerSoft : kGreenSoft,
              child: Icon(bad ? Icons.cancel_outlined : Icons.local_shipping_outlined,
                  color: bad ? kDanger : kGreen),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(t.stageLabel.isEmpty ? t.status : t.stageLabel,
                      style: headingStyle(size: 19)),
                  if (t.active && t.eta.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 2),
                      child: Text(trx('Estimated time: {0}', [t.eta]), style: const TextStyle(color: kMuted)),
                    ),
                  if (t.storeName.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 2),
                      child: Text(t.storeName, style: const TextStyle(color: kMuted)),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _timelineCard(GuestTrackData t) {
    final steps = t.timeline;
    if (steps.isEmpty) return const SizedBox.shrink();
    return AppCard(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(trx('Order progress'), style: headingStyle(size: 17)),
            const SizedBox(height: 10),
            for (var i = 0; i < steps.length; i++)
              OrderStepRow(step: steps[i], last: i == steps.length - 1, bad: t.ended && steps[i].current),
          ],
        ),
      ),
    );
  }

  Widget _riderCard(GuestTrackData t) {
    return AppCard(
      child: ListTile(
        leading: const CircleAvatar(backgroundColor: kOrangeSoft, child: Icon(Icons.two_wheeler_rounded, color: kOrange)),
        title: Text(t.riderName, style: const TextStyle(fontWeight: FontWeight.w800)),
        subtitle: Text(trx('Your rider')),
        // phone sirf tab jab server de (order raste mein ho)
        trailing: t.riderPhone.isEmpty
            ? null
            : IconButton.filled(
                tooltip: trx('Call rider'),
                style: IconButton.styleFrom(backgroundColor: kGreen),
                onPressed: () => _call(t.riderPhone),
                icon: const Icon(Icons.call_rounded),
              ),
      ),
    );
  }

  Widget _summaryCard(GuestTrackData t) {
    return AppCard(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          children: [
            _line('Items', '${t.itemsCount}'),
            _line('Payment', trx('Cash on Delivery')),
            const Divider(height: 18),
            _line('Total', rs(t.total), big: true),
          ],
        ),
      ),
    );
  }

  Widget _line(String label, String value, {bool big = false}) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(
          children: [
            Expanded(
                child: Text(label,
                    style: TextStyle(color: big ? kInk : kMuted, fontWeight: big ? FontWeight.w800 : FontWeight.w500))),
            Text(value,
                style: TextStyle(fontSize: big ? 18 : 14.5, fontWeight: big ? FontWeight.w900 : FontWeight.w700, color: kInk)),
          ],
        ),
      );
}
