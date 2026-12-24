import 'package:flutter/material.dart';

import '../models/vendor.dart';
import '../services/api.dart';
import '../services/app_state.dart';
import '../services/push.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/section_title.dart';
import 'alert_settings.dart';
import 'busy_mode.dart';
import 'coupons.dart';
import 'customer_signup.dart';
import 'deals.dart';
import 'disputes.dart';
import 'help.dart';
import 'item_schedule.dart';
import 'menu_quality.dart';
import 'offers.dart';
import 'branches.dart';
import 'documents.dart';
import 'expenses.dart';
import 'payouts.dart';
import 'staff.dart';
import 'support_tickets.dart';
import 'performance.dart';
import 'permissions_help.dart';
import 'profile.dart';
import 'profit.dart';
import 'purchases.dart';
import 'returns.dart';
import 'promote.dart';
import 'reviews.dart';
import 'rider_cash.dart';
import 'statements.dart';
import 'store_settings.dart';

/// More tab: store ka chhota card, Rider cash (Phase V12), Coupons + Offers (Phase V13), Reviews (Phase V14), Store settings (Phase V15),
/// Account (Profile, Password, Alert settings, Madad - Phase V16), Account delete, logout, version.
class MoreScreen extends StatelessWidget {
  final VoidCallback onLogout;
  const MoreScreen({super.key, required this.onLogout});

  Future<void> _confirmLogout(BuildContext context) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Logout'),
        content: const Text('Are you sure you want to log out?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No')),
          FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(80, 44)),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Logout'),
          ),
        ],
      ),
    );
    if (ok == true) onLogout();
  }

  /// onTap null = abhi nahi bana.
  Widget _tile(IconData icon, String title, VoidCallback? onTap) => ListTile(
        onTap: onTap,
        enabled: onTap != null,
        leading: Icon(icon, color: onTap != null ? kPrimary : kMuted),
        title: Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
        subtitle: onTap == null ? const Text('Coming soon') : null,
        trailing: onTap == null ? null : const Icon(Icons.chevron_right),
      );

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final v = state.vendor;
    final cashPending = state.dashboard?.riderCash.count ?? 0;
    final ratingCount = v?.ratingCount ?? 0;
    return RefreshIndicator(
      onRefresh: state.refresh,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(16),
        children: [
          if (v != null) _StoreCard(v: v),
          const SectionTitle('Alerts'),
          Card(
            child: Column(children: [
              const _AlertsTile(),
              _tile(Icons.tune_outlined, 'Alert settings', () => openAlertSettingsScreen(context)),
            ]),
          ),
          FutureBuilder<Set<String>>(
            future: Api.hiddenMenu(),
            builder: (context, snap) {
              // jawab aane tak flag wale items chhupe rahein
              final hidden = snap.data ?? const {'vendor_coupons', 'vendor_deals', 'vendor_promote', 'vendor_payouts', 'vendor_purchases', 'vendor_expenses', 'vendor_profit'};
              Widget group(String title, List<(String, IconData, String, VoidCallback?)> items) {
                final shown = items.where((i) => !hidden.contains(i.$1)).toList();
                if (shown.isEmpty) return const SizedBox.shrink();
                return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  SectionTitle(title),
                  Card(child: Column(children: [for (final i in shown) _tile(i.$2, i.$3, i.$4)])),
                ]);
              }

              return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                group('Orders', [
                  ('vendor_pause', Icons.pause_circle_outline, 'Busy mode', () => showBusyModeSheet(context)),
                  ('vendor_disputes', Icons.report_problem_outlined, 'Disputes', () => openDisputesScreen(context)),
                ]),
                group('Menu', [
                  ('vendor_item_schedule', Icons.schedule, 'Item schedule', () => openItemScheduleScreen(context)),
                  ('vendor_menu_quality', Icons.fact_check_outlined, 'Menu quality', () => openMenuQualityScreen(context)),
                ]),
                group('Marketing', [
                  ('vendor_offers', Icons.bolt_outlined, 'Offers', () => openOffersScreen(context)),
                  ('vendor_coupons', Icons.local_offer_outlined, 'Coupons', () => openCouponsScreen(context)),
                  ('vendor_deals', Icons.card_giftcard, 'Deals', () => openDealsScreen(context)),
                  ('vendor_promote', Icons.campaign_outlined, 'Promote', () => openPromoteScreen(context)),
                ]),
                group('Money', [
                  (
                    'vendor_rider_cash',
                    Icons.payments_outlined,
                    cashPending > 0 ? 'Cash from riders ($cashPending pending)' : 'Cash from riders',
                    () => openRiderCashScreen(context)
                  ),
                  ('vendor_my_performance', Icons.insights, 'Performance', () => openPerformanceScreen(context)),
                  ('vendor_returns', Icons.assignment_return_outlined, 'Returns', () => Navigator.push(context,
                      MaterialPageRoute(builder: (_) => ReturnsScreen(purchases: !hidden.contains('vendor_purchases'))))),
                  ('vendor_purchases', Icons.shopping_cart_outlined, 'Purchases', () => openPurchasesScreen(context)),
                  ('vendor_expenses', Icons.receipt_outlined, 'Expenses', () => openExpensesScreen(context)),
                  ('vendor_profit', Icons.bar_chart, 'Profit', () => openProfitScreen(context)),
                  ('vendor_payouts', Icons.account_balance_outlined, 'Payouts', () => openPayoutsScreen(context)),
                  ('vendor_statements', Icons.picture_as_pdf_outlined, 'Statements', () => openStatementsScreen(context)),
                ]),
                group('Store', [
                  ('vendor_settings', Icons.storefront_outlined, 'Store settings', () => openStoreSettingsScreen(context)),
                  (
                    'vendor_reviews',
                    Icons.star_outline_rounded,
                    ratingCount > 0 ? 'Reviews ($ratingCount)' : 'Reviews',
                    () => openReviewsScreen(context)
                  ),
                  ('vendor_branches', Icons.store_mall_directory_outlined, 'Branches', () => openBranchesScreen(context)),
                  ('vendor_staff', Icons.group_outlined, 'Staff', () => openStaffScreen(context)),
                  ('vendor_customer_signup', Icons.person_add_alt_1_outlined, 'Create customer account', () => openCustomerSignupScreen(context)),
                  ('vendor_documents', Icons.folder_outlined, 'Documents', () => openDocumentsScreen(context)),
                ]),
                group('Help', [
                  ('help', Icons.support_agent_outlined, 'Help & support', () => openHelpScreen(context)),
                  ('vendor_support', Icons.confirmation_number_outlined, 'Support tickets', () => openSupportScreen(context)),
                ]),
              ]);
            },
          ),
          const SectionTitle('Account'),
          Card(
            child: Column(children: [
              _tile(Icons.person_outline, 'Profile', () => openProfileScreen(context)),
              _tile(Icons.lock_outline, 'Change password', () => openChangePasswordScreen(context)),
            ]),
          ),
          const SizedBox(height: 16),
          OutlinedButton.icon(
            onPressed: () => _confirmLogout(context),
            icon: const Icon(Icons.logout),
            label: const Text('Logout'),
            style: OutlinedButton.styleFrom(foregroundColor: Colors.red.shade700),
          ),
          const SizedBox(height: 4),
          TextButton(
            onPressed: () => openDeleteAccountScreen(context),
            style: TextButton.styleFrom(foregroundColor: Colors.red.shade700),
            child: const Text('Delete account'),
          ),
          const SizedBox(height: 12),
          const Center(
            child: Text('Version $kAppVersion', style: TextStyle(color: Colors.black45, fontSize: 12)),
          ),
        ],
      ),
    );
  }
}

class _StoreCard extends StatelessWidget {
  final Vendor v;
  const _StoreCard({required this.v});

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            CircleAvatar(
              radius: 28,
              backgroundColor: kTeal.withValues(alpha: 0.12),
              child: Text(v.initial,
                  style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w900, color: kTeal)),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(v.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
                  const SizedBox(height: 2),
                  Text([v.phone, v.city].where((e) => e.isNotEmpty).join('  •  '),
                      style: const TextStyle(color: Colors.black54)),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      const Icon(Icons.star_rounded, size: 18, color: Colors.amber),
                      const SizedBox(width: 3),
                      Text(v.ratingCount > 0 ? '${v.rating.toStringAsFixed(1)} (${v.ratingCount})' : 'No ratings yet',
                          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                      const SizedBox(width: 12),
                      Text('Commission ${numText(v.commissionPercent)}%',
                          style: const TextStyle(color: Colors.black54, fontSize: 13)),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// "Alerts & permissions": notification band ho to laal nishan; tap par madad screen (ijazat + battery).
class _AlertsTile extends StatefulWidget {
  const _AlertsTile();

  @override
  State<_AlertsTile> createState() => _AlertsTileState();
}

class _AlertsTileState extends State<_AlertsTile> {
  late Future<bool> _on = Push.notificationsOn();

  Future<void> _open() async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const PermissionsHelpScreen()));
    if (mounted) setState(() => _on = Push.notificationsOn());
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<bool>(
      future: _on,
      builder: (context, snap) {
        final off = snap.data == false;
        return ListTile(
          onTap: _open,
          leading: Icon(off ? Icons.notifications_off_outlined : Icons.notifications_active_outlined,
              color: off ? Colors.red.shade600 : kTeal),
          title: const Text('Alerts & permissions', style: TextStyle(fontWeight: FontWeight.w700)),
          subtitle: Text(
            off ? 'Notifications are off - you will not get new order alerts' : 'New order alerts, battery, sound',
            style: TextStyle(color: off ? Colors.red.shade700 : Colors.black54, fontSize: 12.5),
          ),
          trailing: const Icon(Icons.chevron_right),
        );
      },
    );
  }
}
