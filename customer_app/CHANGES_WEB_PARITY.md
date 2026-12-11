# Web parity - customer app changes

## Step 1 - Design (like the web shop theme)
- lib/theme.dart: colours from the web's shop_theme.css (brand #d9480f, bg #fbf7f0, ink #1c1917, leaf #2f7d4f); hard shadow (kHardShadow, kSoftShadow is now the same); filled button has an ink border.
- lib/screens/home_tab.dart, lib/widgets/crash_view.dart: theme constants instead of the old hex values.

## Step 2 - Home in the web's order
- NEW lib/widgets/home_order_block.dart: "Order again" (previous delivered orders, 1-tap reorder, a question about replacing the old cart) + a "Track" strip for an order in progress. Logged-in only; on error it stays silently empty.
- lib/screens/home_tab.dart: section order: header, search, reorder + track, store types (+ "All stores" chip), banners, categories, free-delivery strip, nearby stores, favourite stores, offers, coupons, recently viewed, products.
- No server or new API changes (existing api/customer/orders/ and orders/<id>/reorder/ are used).
- The Delivery/Pickup toggle comes in Step 3 (needs a server endpoint).
