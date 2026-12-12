import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:geolocator/geolocator.dart';

import '../models/cart.dart';
import '../models/checkout.dart';
import '../services/api.dart';
import '../services/app_state.dart';
import '../services/guest_rules.dart';
import '../services/guest_store.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/busy_button.dart';
import '../widgets/content_width.dart';
import '../widgets/notice_card.dart';
import 'guest_otp_screen.dart';
import 'login.dart';
import 'order_success.dart';
import '../widgets/app_card.dart';
import '../l10n/strings.dart';

/// Bina login order: naam, phone, address (+ map pin), delivery, cart ka khulasa, sirf Cash on Delivery.
/// Server: POST /api/customer/guest/order/ (app/customer/views_guest_order.py).
/// - `idempotency_key` ek koshish ke liye ek hi: net toote to dobara dabane par wahi key (naya order nahi banta).
///   Naam / phone / address / delivery / items badlen to nayi key.
/// - `expected_total` bheji jati hai: qeemat badle to server `price_changed` deta hai, naya total dikha kar dobara order.
/// - `otp_required` par OTP screen, phir wahi order khud dobara bheja jata hai.
class GuestCheckoutScreen extends StatefulWidget {
  const GuestCheckoutScreen({super.key});

  @override
  State<GuestCheckoutScreen> createState() => _GuestCheckoutScreenState();
}

class _GuestCheckoutScreenState extends State<GuestCheckoutScreen> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _phone = TextEditingController();
  final _address = TextEditingController();

  String _delivery = 'standard';
  double? _lat;
  double? _lng;
  bool _gpsBusy = false;
  String? _gpsMessage;

  String? _key; // order ki key: jab tak order ka nateeja na mile wahi rahe
  String? _keySig; // jis niyat (naam / phone / ...) ki ye key hai
  bool _placing = false;
  String? _error;
  bool _showLogin = false; // phone_registered par "Login" ka button
  bool _netRetry = false;

  /// Server ne jo total bataya (price_changed par): niyat ke nishan ke hisab se.
  final Map<String, double> _learnedTotal = {};

  @override
  void initState() {
    super.initState();
    _prefill();
  }

  @override
  void dispose() {
    _name.dispose();
    _phone.dispose();
    _address.dispose();
    super.dispose();
  }

  Future<void> _prefill() async {
    final g = await GuestStore.loadProfile();
    if (!mounted || g.isEmpty) return;
    setState(() {
      if (_name.text.isEmpty) _name.text = g.name;
      if (_phone.text.isEmpty) _phone.text = g.phone;
      if (_address.text.isEmpty) _address.text = g.address;
      _lat ??= g.lat;
      _lng ??= g.lng;
    });
  }

  void _toast(String m) {
    if (mounted) AppScope.read(context).say(m);
  }

  void _edited() {
    if (_error != null || _netRetry || _showLogin) {
      setState(() {
        _error = null;
        _netRetry = false;
        _showLogin = false;
      });
    }
  }

  String _sig(List<Map<String, dynamic>> items) => guestIntentSignature(
        name: _name.text,
        phone: _phone.text.trim().isEmpty ? '0300' : _phone.text,
        address: _address.text,
        deliveryType: _delivery,
        items: items,
        lat: _lat,
        lng: _lng,
      );

  // ------------------------------------------------------------------ map pin (GPS)

  Future<void> _pin() async {
    if (_gpsBusy) return;
    setState(() {
      _gpsBusy = true;
      _gpsMessage = null;
    });
    String? msg;
    try {
      if (!await Geolocator.isLocationServiceEnabled()) {
        msg = 'Location (GPS) is off on your phone. Turn it on and try again.';
      } else {
        var perm = await Geolocator.checkPermission();
        if (perm == LocationPermission.denied) perm = await Geolocator.requestPermission();
        if (perm == LocationPermission.denied) {
          msg = 'Location permission wasn\'t granted. You can still order with your address.';
        } else if (perm == LocationPermission.deniedForever) {
          msg = 'Location permission is off. Turn it on in phone Settings > App > Permissions, or order with your address.';
        } else {
          final pos = await Geolocator.getCurrentPosition(
            locationSettings: const LocationSettings(accuracy: LocationAccuracy.high, timeLimit: Duration(seconds: 15)),
          );
          if (!mounted) return;
          setState(() {
            _lat = pos.latitude;
            _lng = pos.longitude;
          });
          msg = trx('Pin added. The rider will see your exact spot.');
        }
      }
    } on TimeoutException {
      msg = 'Getting your location took too long. Try again in an open area.';
    } catch (_) {
      msg = 'Could not get your location. You can still order with your address.';
    }
    if (!mounted) return;
    setState(() {
      _gpsBusy = false;
      _gpsMessage = msg;
    });
  }

  // ------------------------------------------------------------------ order

  /// Dikhane wala / bheji jane wali raqam: server ka sikha hua total, warna standard delivery par cart ka total.
  double? _expected(String sig, double cartTotal) {
    final learned = _learnedTotal[sig];
    if (learned != null) return learned;
    return _delivery == 'standard' ? cartTotal : null;
  }

  Future<void> _place() async {
    if (_placing) return;
    if (!(_form.currentState?.validate() ?? false)) return;
    final state = AppScope.read(context);
    final cartData = state.cart.data;
    final items = state.cart.guestItems;
    if (cartData == null || items.isEmpty) {
      _toast(trx('Your cart is empty.'));
      return;
    }
    if (!cartData.canCheckout) {
      setState(() => _error = cartData.checkoutMessage.isNotEmpty
          ? cartData.checkoutMessage
          : trx('Please fix your cart and try again.'));
      return;
    }
    FocusScope.of(context).unfocus();
    HapticFeedback.mediumImpact();
    setState(() {
      _placing = true;
      _error = null;
      _showLogin = false;
      _netRetry = false;
    });
    await _submit(items, cartData.total, 0);
    if (mounted) setState(() => _placing = false);
  }

  /// Order bhejo. `round` 0 = pehli koshish; OTP ke baad ek hi dafa dobara (round 1).
  Future<void> _submit(List<Map<String, dynamic>> items, double cartTotal, int round) async {
    final state = AppScope.read(context);
    final nav = Navigator.of(context);
    final sig = _sig(items);
    if (_key == null || _keySig != sig) {
      _key = newGuestKey();
      _keySig = sig;
    }
    final phone = _phone.text.trim();
    final token = await GuestStore.validOtpToken(phone);
    try {
      final r = await Api.placeGuestOrder(
        name: _name.text.trim(),
        phone: phone,
        address: _address.text.trim(),
        items: items,
        idempotencyKey: _key!,
        deliveryType: _delivery,
        lat: _lat,
        lng: _lng,
        expectedTotal: _expected(sig, cartTotal),
        otpToken: token,
      );
      _key = null;
      _keySig = null;
      await _onPlaced(r);
      if (!mounted) return;
      HapticFeedback.heavyImpact();
      unawaited(nav.pushReplacement(MaterialPageRoute<void>(builder: (_) => GuestOrderSuccessScreen(result: r))));
      return;
    } on ApiException catch (e) {
      if (!mounted) return;
      // OTP chahiye: OTP screen, phir wahi order (wahi key) khud dobara
      if (e.code == 'otp_required') {
        if (round >= 1) {
          await GuestStore.clearOtpToken();
          setState(() => _error = trx('We could not verify your phone number. Please try again.'));
          return;
        }
        final tok = await nav.push<String>(
            MaterialPageRoute<String>(builder: (_) => GuestOtpScreen(phone: phone, name: _name.text.trim())));
        if (!mounted) return;
        if (tok == null || tok.isEmpty) {
          setState(() => _error = trx('Phone verification is needed to place your order.'));
          return;
        }
        await _submit(items, cartTotal, round + 1);
        return;
      }
      if (e.code == 'price_changed') {
        _key = null;
        _keySig = null;
        final t = toD(e.data['total'], -1);
        if (t >= 0) _learnedTotal[sig] = t;
        setState(() => _error = t >= 0
            ? trx('Prices have changed. The new total is {0}. Please review and order again.', [rs(t)])
            : guestErrorMessage('price_changed', e.message));
        unawaited(state.cart.refresh(silent: true));
        return;
      }
      // Net toota ya server 5xx: order shayad ban gaya ho. Wahi key rakho: dobara dabane par wahi order milega.
      if (!guestErrorIsDefinitive(e.code, e.status)) {
        setState(() {
          _error = '${e.message}\nTap again: if the order was already placed, it will not be created twice.';
          _netRetry = true;
        });
        return;
      }
      // Server ne saaf mana kiya: order nahi bana
      _key = null;
      _keySig = null;
      setState(() {
        _error = guestErrorMessage(e.code, e.message);
        _showLogin = e.code == 'phone_registered' || e.code == 'guest_disabled' || e.code == 'guest_limit';
      });
      if (const {'cart_invalid', 'out_of_stock'}.contains(e.code)) {
        unawaited(state.cart.refresh(silent: true));
      }
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _error = trx('Could not confirm your order. Tap again, it will not be placed twice.');
        _netRetry = true;
      });
    }
  }

  /// Order ban gaya: details agli baar ke liye save, order ki list mein jodo, guest cart khali.
  Future<void> _onPlaced(GuestPlaceResult r) async {
    await GuestStore.saveProfile(GuestProfile(
        name: _name.text.trim(), phone: _phone.text.trim(), address: _address.text.trim(), lat: _lat, lng: _lng));
    if (r.trackToken.isNotEmpty) {
      await GuestStore.addOrder(GuestOrderRecord(
        orderNo: r.order.orderNo,
        trackToken: r.trackToken,
        trackingUrl: r.trackingUrl,
        total: r.order.total,
        placedAt: DateTime.now(),
      ));
    }
    if (!mounted) return;
    await AppScope.read(context).cart.clear(); // login ke baghair: sirf phone ka cart khali hota hai
  }

  Future<void> _login() async {
    final ok = await ensureLoggedIn(context);
    if (ok && mounted) Navigator.of(context).pop(); // login par guest cart khud server cart mein jud jata hai
  }

  // ------------------------------------------------------------------ build

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final cartOrNull = state.cart.data;
    final items = state.cart.guestItems;
    final empty = cartOrNull == null || items.isEmpty;
    final cart = cartOrNull ?? CartData.empty;
    final sig = empty ? '' : _sig(items);
    final shown = empty ? 0.0 : (_learnedTotal[sig] ?? (_delivery == 'standard' ? cart.total : cart.subtotal));

    return Scaffold(
      appBar: AppBar(title: Text(trx('Order without login'))),
      body: SafeArea(
        child: empty
            ? Center(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(trx('Your cart is empty.'), style: TextStyle(color: kMuted)),
                      const SizedBox(height: 12),
                      OutlinedButton(onPressed: () => Navigator.of(context).maybePop(), child: Text(trx('Back'))),
                    ],
                  ),
                ),
              )
            : Column(
                children: [
                  Expanded(
                    child: GestureDetector(
                      behavior: HitTestBehavior.translucent,
                      onTap: () => FocusManager.instance.primaryFocus?.unfocus(),
                      child: SingleChildScrollView(
                        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
                        padding: const EdgeInsets.fromLTRB(16, 12, 16, 20),
                        child: ContentWidth(
                          child: Form(
                            key: _form,
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                _Title(trx('Your details')),
                                TextFormField(
                                  controller: _name,
                                  textCapitalization: TextCapitalization.words,
                                  textInputAction: TextInputAction.next,
                                  decoration: InputDecoration(labelText: trx('Name')),
                                  onChanged: (_) => _edited(),
                                  validator: (v) =>
                                      (v ?? '').trim().length < 3 ? trx('Enter your name (at least 3 letters)') : null,
                                ),
                                const SizedBox(height: 12),
                                TextFormField(
                                  controller: _phone,
                                  keyboardType: TextInputType.phone,
                                  textInputAction: TextInputAction.next,
                                  inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9+\- ]'))],
                                  decoration: InputDecoration(labelText: trx('Phone'), hintText: '03XXXXXXXXX'),
                                  onChanged: (_) => _edited(),
                                  validator: (v) =>
                                      isValidGuestPhone(v ?? '') ? null : trx('Enter a valid phone number (03XXXXXXXXX)'),
                                ),
                                const SizedBox(height: 12),
                                TextFormField(
                                  controller: _address,
                                  minLines: 2,
                                  maxLines: 4,
                                  maxLength: 500,
                                  textCapitalization: TextCapitalization.sentences,
                                  decoration: InputDecoration(
                                      labelText: trx('Delivery address'), hintText: trx('Area, building, landmark')),
                                  onChanged: (_) => _edited(),
                                  validator: (v) => (v ?? '').trim().length < 10
                                      ? trx('Enter your full address (area, building, landmark)')
                                      : null,
                                ),
                                const SizedBox(height: 4),
                                Text(trx('Deliver the order to your current location?'),
                                    style: const TextStyle(fontWeight: FontWeight.w700)),
                                const SizedBox(height: 6),
                                OutlinedButton.icon(
                                  onPressed: _gpsBusy ? null : _pin,
                                  icon: _gpsBusy
                                      ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                                      : Icon(_lat != null ? Icons.location_on_rounded : Icons.my_location_rounded),
                                  label: Text(_lat != null ? trx('Pin added - update') : trx('Yes, use my current location')),
                                ),
                                if (_gpsMessage != null)
                                  Padding(
                                    padding: const EdgeInsets.only(top: 6),
                                    child: Text(_gpsMessage!, style: const TextStyle(color: kMuted, fontSize: 13)),
                                  ),
                                const SizedBox(height: 18),
                                const _Title('Delivery'),
                                SegmentedButton<String>(
                                  segments: [
                                    ButtonSegment(
                                        value: 'standard', label: Text(trx('Delivery')), icon: Icon(Icons.delivery_dining_rounded)),
                                    ButtonSegment(
                                        value: 'pickup', label: Text(trx('Pickup')), icon: Icon(Icons.storefront_rounded)),
                                  ],
                                  selected: {_delivery},
                                  onSelectionChanged: (v) => setState(() {
                                    _delivery = v.first;
                                    _error = null;
                                    _netRetry = false;
                                    _showLogin = false;
                                  }),
                                ),
                                if (cart.deliveryTime.isNotEmpty && _delivery == 'standard')
                                  Padding(
                                    padding: const EdgeInsets.only(top: 6),
                                    child: Text(trx('Estimated time: {0}', [cart.deliveryTime]),
                                        style: const TextStyle(color: kMuted, fontSize: 13)),
                                  ),
                                const SizedBox(height: 18),
                                _Title(trx('Your order')),
                                AppCard(
                                  child: Padding(
                                    padding: const EdgeInsets.all(14),
                                    child: Column(
                                      children: [
                                        if (cart.store != null)
                                          Align(
                                            alignment: Alignment.centerLeft,
                                            child: Padding(
                                              padding: const EdgeInsets.only(bottom: 8),
                                              child: Text('From ${cart.store!.name}',
                                                  style: const TextStyle(color: kMuted, fontWeight: FontWeight.w600)),
                                            ),
                                          ),
                                        for (final l in cart.items)
                                          _Row('${l.name} x ${l.quantity}', rs(l.lineTotal)),
                                        const Divider(height: 18),
                                        _Row('Subtotal', rs(cart.subtotal)),
                                        if (_delivery == 'standard')
                                          _Row('Delivery', cart.deliveryFee <= 0 ? 'Free' : rs(cart.deliveryFee))
                                        else
                                          _Row('Delivery', trx('Pickup - no delivery fee')),
                                        const Divider(height: 18),
                                        _Row('Total', rs(shown), big: true),
                                      ],
                                    ),
                                  ),
                                ),
                                const SizedBox(height: 12),
                                Container(
                                  padding: const EdgeInsets.all(12),
                                  decoration: BoxDecoration(color: kOrangeSoft, borderRadius: BorderRadius.circular(14)),
                                  child: Row(
                                    children: [
                                      Icon(Icons.payments_outlined, color: kOrangeDark),
                                      SizedBox(width: 10),
                                      Expanded(
                                        child: Text(trx('Cash on Delivery - pay when your order arrives.'),
                                            style: TextStyle(color: kOrangeDark, fontWeight: FontWeight.w700)),
                                      ),
                                    ],
                                  ),
                                ),
                                if (!cart.canCheckout && cart.checkoutMessage.isNotEmpty) ...[
                                  const SizedBox(height: 12),
                                  NoticeCard(text: cart.checkoutMessage, level: NoticeLevel.warn),
                                ],
                                if (_error != null) ...[
                                  const SizedBox(height: 12),
                                  NoticeCard(
                                    text: _error!,
                                    level: NoticeLevel.error,
                                    actionLabel: _showLogin ? 'Log in' : null,
                                    onAction: _showLogin ? _login : null,
                                  ),
                                ],
                              ],
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                  Container(
                    padding: const EdgeInsets.fromLTRB(16, 10, 16, 12),
                    decoration: const BoxDecoration(
                      color: Colors.white,
                      border: Border(top: BorderSide(color: kBorder)),
                      boxShadow: kSoftShadow,
                    ),
                    child: ContentWidth(
                      shrinkHeight: true,
                      child: BusyButton(
                        label: _netRetry ? trx('Try again - {0}', [rs(shown)]) : trx('Place order - {0}', [rs(shown)]),
                        busy: _placing,
                        icon: Icons.check_circle_outline_rounded,
                        onPressed: cart.canCheckout ? _place : null,
                      ),
                    ),
                  ),
                ],
              ),
      ),
    );
  }
}

class _Title extends StatelessWidget {
  final String text;
  const _Title(this.text);

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Text(text, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: kInk)),
      );
}

class _Row extends StatelessWidget {
  final String label;
  final String value;
  final bool big;
  const _Row(this.label, this.value, {this.big = false});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(
          children: [
            Expanded(
                child: Text(label,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(color: big ? kInk : kMuted, fontWeight: big ? FontWeight.w800 : FontWeight.w500))),
            const SizedBox(width: 8),
            Text(value,
                style: TextStyle(fontSize: big ? 18 : 14.5, fontWeight: big ? FontWeight.w900 : FontWeight.w700, color: kInk)),
          ],
        ),
      );
}
