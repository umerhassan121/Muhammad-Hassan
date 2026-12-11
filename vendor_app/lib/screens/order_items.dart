import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/empty_state.dart';
import '../widgets/load_view.dart';

/// Web Step 7 (V-B): order ka item badalna / hatana (out-of-stock par). Sirf order ready hone se pehle.
/// Server mashware deta hai (usi category ka, stock wala). Customer ko khud khabar jati hai, paisa server par theek hota hai.
/// Kamyab badlav par `true` wapas (detail taza karne ke liye).
Future<bool> openOrderItemsScreen(BuildContext context, int orderId, String orderNo) async {
  final r = await pushScoped<bool>(context, OrderItemsScreen(orderId: orderId, orderNo: orderNo));
  return r == true;
}

class OrderItemsScreen extends StatefulWidget {
  final int orderId;
  final String orderNo;
  const OrderItemsScreen({super.key, required this.orderId, required this.orderNo});

  @override
  State<OrderItemsScreen> createState() => _OrderItemsScreenState();
}

class _OrderItemsScreenState extends State<OrderItemsScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  bool _busy = false;
  bool _changed = false;

  Future<void> _change(Map<String, dynamic> item, String change, {int? productId, String? withName}) async {
    if (_busy) return;
    final name = s(item['name']);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(change == 'remove' ? 'Remove item?' : 'Replace item?'),
        content: Text(change == 'remove'
            ? '"$name" will be removed from the order and the total will decrease. The customer will be notified.'
            : '"$name" will be replaced with "$withName". The customer will be notified.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Yes')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    final st = AppScope.read(context);
    setState(() => _busy = true);
    try {
      final r = await Api.changeOrderItem(widget.orderId, toI(item['id']), change, productId: productId);
      _changed = true;
      st.toast(s(r['message']));
      st.ordersChanged();
      _key.currentState?.reload();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      st.toast(e.message);
      _key.currentState?.reload(); // kisi aur ne pehle badal diya ho to taza haalat
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) Navigator.of(context).pop(_changed);
      },
      child: Scaffold(
        appBar: AppBar(title: Text('Items #${widget.orderNo}')),
        body: LoadView<Map<String, dynamic>>(
          key: _key,
          loader: () => Api.orderItems(widget.orderId),
          builder: (context, d, reload) {
            final items = listOfMaps(d['items']);
            final editable = d['editable'] == true;
            final canRemove = d['can_remove'] == true;
            return ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
              children: [
                if (!editable)
                  const EmptyState(icon: Icons.lock_outline, title: 'Changes no longer possible',
                      message: 'Items can be changed only before the order is ready.')
                else ...[
                  const Text('If an item is out of stock, remove it or replace it with another item from the same store.',
                      style: TextStyle(color: kMuted, fontSize: 13)),
                  const SizedBox(height: 8),
                  if (!canRemove)
                    const Text('This is the only item - reject the order instead of removing it.',
                        style: TextStyle(color: kWarn, fontSize: 13, fontWeight: FontWeight.w600)),
                ],
                for (final it in items)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Row(children: [
                          Expanded(
                            child: Text(s(it['name']), style: const TextStyle(fontWeight: FontWeight.w800)),
                          ),
                          Text(rs(it['total']), style: const TextStyle(fontWeight: FontWeight.w800)),
                        ]),
                        Text('${numText(it['qty'])} x ${rs(it['price'])}', style: const TextStyle(color: kMuted, fontSize: 12)),
                        if (editable) ...[
                          const SizedBox(height: 8),
                          if (listOfMaps(it['candidates']).isEmpty)
                            const Text('No in-stock replacement suggestions found.',
                                style: TextStyle(color: kMuted, fontSize: 12))
                          else ...[
                            const Text('Replace with:', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
                            Wrap(spacing: 6, children: [
                              for (final c in listOfMaps(it['candidates']))
                                ActionChip(
                                  label: Text('${s(c['name'])} (${rs(c['price'])})'),
                                  onPressed: _busy
                                      ? null
                                      : () => _change(it, 'replace', productId: toI(c['id']), withName: s(c['name'])),
                                ),
                            ]),
                          ],
                          if (canRemove)
                            Align(
                              alignment: Alignment.centerRight,
                              child: TextButton.icon(
                                onPressed: _busy ? null : () => _change(it, 'remove'),
                                style: TextButton.styleFrom(foregroundColor: kBad),
                                icon: const Icon(Icons.remove_circle_outline),
                                label: const Text('Remove'),
                              ),
                            ),
                        ],
                      ]),
                    ),
                  ),
              ],
            );
          },
        ),
      ),
    );
  }
}
