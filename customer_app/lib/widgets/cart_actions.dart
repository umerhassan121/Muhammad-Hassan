import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'options_sheet.dart';
import '../models/home.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../l10n/strings.dart';

/// Product ko cart mein daalo - Search, Store page aur Product page sab yahi use karte hain.
/// Guest ke liye phone mein, login customer ke liye server par. Doosre store ka maal ho to poochta hai
/// (\"Purana cart khali karein?\"). Kamyab hone par `true`.
/// `stock`: guest ke liye hadd (0 = maloom nahi; login ke liye server khud stock dekhta hai).
Future<bool> addProductToCart(
  BuildContext context, {
  required ProductCard card,
  int qty = 1,
  int stock = 0,
}) async {
  final state = AppScope.read(context);
  final navigator = Navigator.of(context);
  final messenger = ScaffoldMessenger.of(context);
  HapticFeedback.lightImpact();
  if (!await chooseOptions(context, card.id) || !context.mounted) return false;

  var out = await state.cart.add(
    productId: card.id,
    storeId: card.storeId,
    storeName: card.storeName,
    qty: qty,
    maxQty: stock,
  );

  if (out.conflict) {
    if (!context.mounted) return false;
    final replace = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Clear your current cart?'),
        content: Text(
          'Your cart has items from "${out.currentStore}". You can only order from one store at a time. '
          'To add items from "${out.newStore.isEmpty ? card.storeName : out.newStore}", your current cart will be cleared.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(trx('Cancel'))),
          FilledButton(onPressed: () => Navigator.of(ctx).pop(true), child: const Text('Clear and add')),
        ],
      ),
    );
    if (replace != true) return false;
    out = await state.cart.add(
      productId: card.id,
      storeId: card.storeId,
      storeName: card.storeName,
      qty: qty,
      maxQty: stock,
      replace: true,
    );
  }

  messenger.hideCurrentSnackBar();
  if (!out.ok) {
    messenger.showSnackBar(SnackBar(content: Text(out.message)));
    return false;
  }
  messenger.showSnackBar(SnackBar(
    content: Text(trx('{0} added to your cart.', [card.name]), maxLines: 2, overflow: TextOverflow.ellipsis),
    action: SnackBarAction(
      label: trx('View cart'),
      textColor: kOrangeSoft,
      onPressed: () {
        navigator.popUntil((r) => r.isFirst);
        state.goTab(2);
      },
    ),
  ));
  return true;
}
