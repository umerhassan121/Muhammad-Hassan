import 'package:flutter/material.dart';

import '../models/orders.dart';
import '../screens/order_detail.dart';
import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import 'net_image.dart';
import 'section_header.dart';
import '../l10n/strings.dart';

/// Phase 2 (web parity): web Home ke do hisse - "Order again" (1 tap reorder) aur chal raha order ki "Track" patti.
/// Sirf login par dikhta hai. Orders na hon / net na ho / error aaye to chupchap kuch nahi dikhata (Home ko nahi rokta).
class HomeOrderBlock extends StatefulWidget {
  /// Home dobara load ho to badalta hai, taake ye bhi taza ho.
  final int refreshToken;
  const HomeOrderBlock({super.key, required this.refreshToken});

  @override
  State<HomeOrderBlock> createState() => _HomeOrderBlockState();
}

class _HomeOrderBlockState extends State<HomeOrderBlock> {
  OrderRow? _active;
  List<OrderRow> _again = const [];
  int _seenOrders = -1;
  bool _loggedIn = false;
  bool _busy = false;
  int _seq = 0;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final st = AppScope.of(context);
    if (st.loggedIn != _loggedIn || st.ordersVersion != _seenOrders) {
      _loggedIn = st.loggedIn;
      _seenOrders = st.ordersVersion;
      _load();
    }
  }

  @override
  void didUpdateWidget(HomeOrderBlock old) {
    super.didUpdateWidget(old);
    if (old.refreshToken != widget.refreshToken) _load();
  }

  Future<void> _load() async {
    final seq = ++_seq;
    if (!_loggedIn) {
      if (mounted) setState(() { _active = null; _again = const []; });
      return;
    }
    OrderListData? active;
    OrderListData? past;
    try {
      active = await Api.orders('active');
    } catch (_) {}
    try {
      past = await Api.orders('past');
    } catch (_) {}
    if (!mounted || seq != _seq) return;
    setState(() {
      _active = (active != null && active.orders.isNotEmpty) ? active.orders.first : null;
      _again = (past?.orders ?? const <OrderRow>[])
          .where((o) => o.stage == OrderStage.delivered && o.itemsCount > 0)
          .take(3)
          .toList();
    });
  }

  Future<void> _reorder(OrderRow o) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      ReorderResult r;
      try {
        r = await Api.reorder(o.id);
      } on ApiException catch (e) {
        if (e.code != 'cart_not_empty') rethrow;
        if (!mounted) return;
        final replace = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: Text(trx('Your cart already has items')),
            content: const Text('Remove the current cart and add items from this order?'),
            actions: [
              TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(trx('Cancel'))),
              FilledButton(
                style: FilledButton.styleFrom(minimumSize: const Size(90, 44)),
                onPressed: () => Navigator.pop(ctx, true),
                child: Text(trx('Yes, replace')),
              ),
            ],
          ),
        );
        if (replace != true || !mounted) return;
        r = await Api.reorder(o.id, replace: true);
      }
      if (!mounted) return;
      final state = AppScope.read(context);
      state.cart.refresh(silent: true);
      if (r.skipped.isNotEmpty || r.reduced.isNotEmpty) {
        await showDialog<void>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: Text('${r.added} ${r.added == 1 ? 'item was' : 'items were'} added to your cart'),
            content: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Some items were low in stock or unavailable:', style: TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 8),
                  for (final line in [...r.skipped, ...r.reduced])
                    Padding(padding: const EdgeInsets.only(bottom: 4), child: Text('• $line')),
                  const SizedBox(height: 6),
                  const Text('Prices are as of today.', style: TextStyle(color: kMuted)),
                ],
              ),
            ),
            actions: [FilledButton(onPressed: () => Navigator.pop(ctx), child: Text(trx('OK')))],
          ),
        );
      } else {
        state.say(r.message.isNotEmpty ? r.message : trx('Added to your cart.'));
      }
      if (mounted) state.goTab(2);
    } on ApiException catch (e) {
      if (mounted) AppScope.read(context).say(e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _openOrder(OrderRow o) => Navigator.of(context).push<void>(
      MaterialPageRoute<void>(builder: (_) => OrderDetailScreen(orderId: o.id, orderNo: o.orderNo)));

  String _date(DateTime? t) {
    if (t == null) return '';
    const m = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return '${t.day} ${m[t.month - 1]}';
  }

  @override
  Widget build(BuildContext context) {
    if (_active == null && _again.isEmpty) return const SizedBox.shrink();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (_again.isNotEmpty) ...[
          SectionHeader(title: trx('Reorder')),
          SizedBox(
            height: 176 * MediaQuery.textScalerOf(context).scale(1),
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              itemCount: _again.length,
              separatorBuilder: (_, __) => const SizedBox(width: 12),
              itemBuilder: (_, i) => _againCard(_again[i], full: _again.length == 1),
            ),
          ),
        ],
        if (_active != null) _activeStrip(_active!),
      ],
    );
  }

  Widget _againCard(OrderRow o, {required bool full}) {
    final w = MediaQuery.sizeOf(context).width;
    return GestureDetector(
      onTap: () => _openOrder(o),
      child: Container(
        width: full ? (w - 32).clamp(240.0, 688.0).toDouble() : (w * 0.8).clamp(240.0, 340.0).toDouble(),
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: kOrangeSoft,
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: kBorder),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                NetImage(
                    path: o.thumb.isNotEmpty ? o.thumb : o.store.logo,
                    width: 48,
                    height: 48,
                    radius: 12,
                    fallbackIcon: Icons.storefront_outlined),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(o.store.name,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontWeight: FontWeight.w800, color: kInk)),
                      Text(o.itemsPreview,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 12, color: kMuted)),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(
                  child: Text('${o.itemsCount} item${o.itemsCount == 1 ? '' : 's'} · ${_date(o.createdAt)}',
                      style: const TextStyle(fontSize: 12, color: kMuted)),
                ),
                Text(rs(o.total), style: const TextStyle(fontWeight: FontWeight.w800, color: kInk)),
              ],
            ),
            const Spacer(),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                style: FilledButton.styleFrom(minimumSize: const Size(64, 42)),
                onPressed: _busy ? null : () => _reorder(o),
                icon: const Icon(Icons.bolt_rounded, size: 18),
                label: Text(trx('Reorder in 1 tap')),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _activeStrip(OrderRow o) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 0),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: () => _openOrder(o),
        child: Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: kInk, width: 1.4),
            boxShadow: kHardShadow,
          ),
          child: Row(
            children: [
              Container(
                width: 40,
                height: 40,
                decoration: const BoxDecoration(color: kOrangeSoft, shape: BoxShape.circle),
                child: const Icon(Icons.local_shipping_outlined, color: kOrange),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(o.statusLabel.isNotEmpty ? o.statusLabel : 'Order in progress',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontWeight: FontWeight.w800, color: kInk)),
                    Text('Order ${o.orderNo}', style: const TextStyle(fontSize: 12, color: kMuted)),
                  ],
                ),
              ),
              Text(trx('Track'), style: TextStyle(fontWeight: FontWeight.w800, color: kOrangeDark)),
              const Icon(Icons.chevron_right_rounded, color: kOrangeDark),
            ],
          ),
        ),
      ),
    );
  }
}
