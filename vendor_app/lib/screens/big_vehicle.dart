import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/load_view.dart';

/// Web Step 7 (V-B): Bari gari (bhaari order). Order accept hone ke baad store gari + kiraya customer ko bhejta hai;
/// customer manzoor kare to fee delivery fee ban jati hai aur order rider ko nahi dikhta. Store apni gari ki tafseel bhi likhta hai.
/// Sab rules server par (web wale `store_orders`); yahan sirf dikhana + bhejna. Badlav par `true` wapas.
Future<bool> openBigVehicleScreen(BuildContext context, int orderId, String orderNo) async {
  final r = await pushScoped<bool>(context, BigVehicleScreen(orderId: orderId, orderNo: orderNo));
  return r == true;
}

class BigVehicleScreen extends StatefulWidget {
  final int orderId;
  final String orderNo;
  const BigVehicleScreen({super.key, required this.orderId, required this.orderNo});

  @override
  State<BigVehicleScreen> createState() => _BigVehicleScreenState();
}

class _BigVehicleScreenState extends State<BigVehicleScreen> {
  final GlobalKey<LoadViewState<Map<String, dynamic>>> _key = GlobalKey();
  final TextEditingController _type = TextEditingController();
  final TextEditingController _fee = TextEditingController();
  final TextEditingController _note = TextEditingController();
  final TextEditingController _vno = TextEditingController();
  final TextEditingController _dphone = TextEditingController();
  int? _driverId; // null = apni (manual) gari
  bool _busy = false;
  bool _changed = false;
  bool _seeded = false;
  String? _error;

  @override
  void dispose() {
    for (final c in [_type, _fee, _note, _vno, _dphone]) {
      c.dispose();
    }
    super.dispose();
  }

  void _seed(Map<String, dynamic> bv) {
    if (_seeded) return;
    _seeded = true;
    _vno.text = s(bv['vehicle_no']);
    _dphone.text = s(bv['driver_phone']);
  }

  Future<void> _post(Map<String, dynamic> body, {String? confirmTitle, String? confirmMsg}) async {
    if (_busy) return;
    if (confirmTitle != null) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(confirmTitle),
          content: Text(confirmMsg ?? ''),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Yes')),
          ],
        ),
      );
      if (ok != true || !mounted) return;
    }
    final st = AppScope.read(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await Api.bigVehicleAction(widget.orderId, body);
      _changed = true;
      st.toast(s(r['message']));
      st.ordersChanged();
      _fee.clear();
      _note.clear();
      _seeded = false;
      _key.currentState?.reload();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      if (mounted) setState(() => _error = e.message);
      _key.currentState?.reload();
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _propose(Map<String, dynamic> bv) {
    final fee = _fee.text.trim();
    if (_type.text.trim().isEmpty && _driverId == null) {
      setState(() => _error = 'Enter the vehicle type (e.g. Suzuki, Pickup, Loader) or choose a vehicle from the list.');
      return;
    }
    if (toD(fee) <= 0) {
      setState(() => _error = 'Enter the fare as a number only (greater than 0).');
      return;
    }
    _post({
      'intent': 'propose',
      'vehicle_type': _type.text.trim(),
      'fee': fee,
      'note': _note.text.trim(),
      if (_driverId != null) 'driver_id': _driverId,
    },
        confirmTitle: 'Send fare?',
        confirmMsg: 'A fare of Rs $fee will be sent to the customer. The order proceeds only if they approve it.');
  }

  Widget _card(String title, List<Widget> children, {Color? color}) => Card(
        color: color,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
            const SizedBox(height: 8),
            ...children,
          ]),
        ),
      );

  String _stateLabel(String st) => switch (st) {
        'proposed' => 'Waiting for customer approval',
        'approved' => 'Customer approved',
        'declined' => 'Customer declined',
        _ => 'No fare sent yet',
      };

  String _driverState(String v) => v == 'accepted' ? 'job accepted' : (v == 'pending' ? 'awaiting response' : v);

  Widget _driverPicker(List<Map<String, dynamic>> drivers) {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const Text('Choose a vehicle (optional)', style: TextStyle(fontWeight: FontWeight.w700)),
      const SizedBox(height: 4),
      RadioListTile<int?>(
        contentPadding: EdgeInsets.zero,
        dense: true,
        value: null,
        groupValue: _driverId,
        onChanged: _busy ? null : (v) => setState(() => _driverId = null),
        title: const Text('Own vehicle (manual)'),
      ),
      for (final dr in drivers)
        RadioListTile<int?>(
          contentPadding: EdgeInsets.zero,
          dense: true,
          value: toI(dr['id']),
          groupValue: _driverId,
          onChanged: (_busy || dr['full'] == true)
              ? null
              : (v) => setState(() {
                    _driverId = v;
                    if (_type.text.trim().isEmpty) _type.text = s(dr['vehicle']);
                  }),
          title: Text('${s(dr['name'])}  -  ${s(dr['vehicle'])}'),
          subtitle: Text([
            dr['live'] == true ? 'Online' : 'Offline',
            if (dr['full'] == true) 'Full' else if (toI(dr['busy']) > 0) '${toI(dr['busy'])} job(s)',
            if (dr['dist_km'] != null) '${dr['dist_km']} km',
            if (dr['rating'] != null) 'Rating ${dr['rating']}',
          ].join(' - ')),
        ),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) Navigator.of(context).pop(_changed);
      },
      child: Scaffold(
        appBar: AppBar(title: Text('Large vehicle #${widget.orderNo}')),
        body: LoadView<Map<String, dynamic>>(
          key: _key,
          loader: () => Api.bigVehicle(widget.orderId),
          builder: (context, root, reload) {
            final bv = asMap(root['big_vehicle']);
            final drivers = listOfMaps(root['drivers']);
            _seed(bv);
            final state = s(bv['state']);
            final drv = bv['driver'] is Map ? asMap(bv['driver']) : null;
            final history = listOfMaps(bv['history']);
            return ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
              children: [
                _card('Status', [
                  Text(_stateLabel(state), style: TextStyle(fontWeight: FontWeight.w800, color: state == 'approved' ? kOk : null)),
                  if (state == 'proposed' || state == 'approved') ...[
                    const SizedBox(height: 4),
                    Text('${s(bv['type'])}  -  ${rs(bv['fee'])}'),
                    if (s(bv['note']).isNotEmpty) Text(s(bv['note']), style: const TextStyle(color: kMuted)),
                  ],
                  if (state == 'proposed' && s(bv['deadline']).isNotEmpty)
                    Text('Respond by: ${dateTimeText(s(bv['deadline']))}', style: const TextStyle(color: kWarn, fontSize: 12)),
                  if (drv != null) Text('Driver: ${s(drv['name'])} (${s(drv['phone'])}) - ${_driverState(s(drv['state']))}'),
                  Text('Fares sent: ${toI(bv['offers_used'])} / ${toI(bv['offers_max'])}',
                      style: const TextStyle(color: kMuted, fontSize: 12)),
                ]),
                if (_error != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(_error!, style: const TextStyle(color: kBad, fontWeight: FontWeight.w700)),
                  ),
                if (bv['can_propose'] == true) ...[
                  const SizedBox(height: 8),
                  _card(state == 'proposed' ? 'Send new fare' : 'Send fare to customer', [
                    if (drivers.isNotEmpty) _driverPicker(drivers),
                    TextField(
                      controller: _type,
                      enabled: !_busy,
                      maxLength: 60,
                      decoration: const InputDecoration(labelText: 'Vehicle type (Suzuki, Pickup, Loader)'),
                    ),
                    TextField(
                      controller: _fee,
                      enabled: !_busy,
                      keyboardType: TextInputType.number,
                      decoration: InputDecoration(labelText: 'Fare (Rs)', helperText: 'Maximum ${rs(bv['max_fee'])}'),
                    ),
                    TextField(
                      controller: _note,
                      enabled: !_busy,
                      maxLength: 200,
                      decoration: const InputDecoration(labelText: 'Note (optional)'),
                    ),
                    const SizedBox(height: 6),
                    FilledButton.icon(
                      onPressed: _busy ? null : () => _propose(bv),
                      icon: _busy
                          ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                          : const Icon(Icons.local_shipping_outlined),
                      label: const Text('Send fare'),
                    ),
                  ]),
                ] else if (state != 'approved' && state != 'proposed')
                  const Padding(
                    padding: EdgeInsets.only(top: 8),
                    child: Text('A fare can be sent only after accepting the order (and not above the limit).',
                        style: TextStyle(color: kMuted, fontSize: 13)),
                  ),
                if (bv['can_withdraw'] == true) ...[
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    onPressed: _busy
                        ? null
                        : () => _post({'intent': 'rider'},
                            confirmTitle: 'Send with a rider?',
                            confirmMsg: 'The vehicle fare will be withdrawn. When you mark the order "Ready", a regular rider will take it.'),
                    icon: const Icon(Icons.two_wheeler),
                    label: const Text('No vehicle, send with a rider'),
                  ),
                ],
                if (bv['can_assign_driver'] == true && drivers.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  _card('Change vehicle', [
                    _driverPicker(drivers),
                    FilledButton(
                      onPressed: _busy ? null : () => _post({'intent': 'driver', 'driver_id': _driverId ?? ''}),
                      child: const Text('Assign this vehicle'),
                    ),
                  ]),
                ],
                if (bv['can_details'] == true) ...[
                  const SizedBox(height: 8),
                  _card('Vehicle details', [
                    TextField(controller: _vno, enabled: !_busy, decoration: const InputDecoration(labelText: 'Vehicle number')),
                    TextField(
                      controller: _dphone,
                      enabled: !_busy,
                      keyboardType: TextInputType.phone,
                      decoration: const InputDecoration(labelText: 'Driver phone'),
                    ),
                    const SizedBox(height: 6),
                    FilledButton(
                      onPressed: _busy ? null : () => _post({'intent': 'details', 'vehicle_no': _vno.text.trim(), 'driver_phone': _dphone.text.trim()}),
                      child: const Text('Save details'),
                    ),
                  ]),
                ],
                if (history.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  _card('Previous fares', [
                    for (final h in history)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 2),
                        child: Text('${s(h['type'])} - ${rs(h['fee'])}  (${s(h['outcome_label'])})  ${dateTimeText(s(h['at']))}',
                            style: const TextStyle(fontSize: 13)),
                      ),
                  ]),
                ],
              ],
            );
          },
        ),
      ),
    );
  }
}
