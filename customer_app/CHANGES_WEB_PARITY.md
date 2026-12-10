# Web parity - customer app badlav

## Step 1 - Design (web shop theme jaisa)
- lib/theme.dart: rang web ke shop_theme.css se (brand #d9480f, bg #fbf7f0, ink #1c1917, leaf #2f7d4f); hard shadow (kHardShadow, kSoftShadow ab wahi); filled button par ink border.
- lib/screens/home_tab.dart, lib/widgets/crash_view.dart: purane hex ki jagah theme constants.

## Step 2 - Home web ki tarteeb par
- NAYA lib/widgets/home_order_block.dart: "Dobara order karein" (pichle delivered orders, 1 tap reorder, purana cart replace ka sawal) + chal rahe order ki "Track" patti. Sirf login par; error par chupchap khali.
- lib/screens/home_tab.dart: sections ki tarteeb: header, search, dobara order + track, dukan ki qism (+ "Sab stores" chip), banners, categories, free-delivery patti, nazdeek stores, pasandida stores, offers, coupons, haal hi mein dekhe, products.
- Server ya naya API nahi badla (maujooda api/customer/orders/ aur orders/<id>/reorder/ istemal hue).
- Delivery/Pickup toggle Step 3 mein aayega (server endpoint chahiye).
