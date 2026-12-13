import '../services/best_location.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:geolocator/geolocator.dart';

import '../models/home.dart';
import '../models/products.dart';
import '../services/api.dart';
import '../services/app_state.dart';
import '../l10n/strings.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/banner_carousel.dart';
import '../widgets/cart_actions.dart';
import '../widgets/content_width.dart';
import '../widgets/empty_state.dart';
import '../widgets/favorite_stores_strip.dart';
import '../widgets/home_order_block.dart';
import '../widgets/product_mini.dart';
import '../widgets/product_tiny_card.dart';
import '../widgets/section_header.dart';
import '../widgets/skeleton.dart';
import '../widgets/store_rows.dart';
import 'area_picker.dart';
import 'coupons_screen.dart';
import 'offers_screen.dart';
import 'product_detail.dart';
import 'search_screen.dart';
import 'store_detail.dart';
import '../widgets/app_card.dart';
import '../widgets/app_chip.dart';
import 'help_screen.dart';

/// Phase 2 (web parity): sections ki tarteeb web Home jaisi: header, search, dobara order + chal raha order, dukan ki qism,
/// banners, categories, free-delivery patti, nazdeek stores, pasandida, offers, coupons, haal hi mein dekhe, products.
/// Home tab (Phase C4): area, search, offers carousel, store types, categories, coupons, offers, stores, recently viewed.
/// Phase C5: store card / banner / dukan ki qism / category ab Store page ya Stores tab (filter ke saath) kholte hain.
/// Phase C6: search bar ab Search screen kholti hai; product dabane par Product page.
///
/// - Pull-to-refresh, skeleton loader, error + retry.
/// - Net band ho to phone mein save kiya hua aakhri Home (shell ki patti 'Internet nahi hai' batati hai).
/// - Area / login badalne par khud dobara load hota hai (AppState.areaVersion).
/// Home ke neeche ek dafa mein itne products aate hain (baqi agle page par, scroll karne par).
const int kHomeProductsPage = 30;

class HomeTab extends StatefulWidget {
  const HomeTab({super.key});

  @override
  State<HomeTab> createState() => _HomeTabState();
}

class _HomeTabState extends State<HomeTab> {
  HomeData? _data;
  ApiException? _error;
  bool _loading = true; // pehli dafa (data nahi) - skeleton
  bool _refreshing = false; // data ke upar patli patti
  int? _master; // bari category khuli ho to uski id
  String _key = '';
  int _seq = 0; // purane (der se aaye) jawab ignore karne ke liye
  bool _promptChecked = false;

  // Neeche ke products (3 ek row): 30-30 ke pages, agle products "Aur products dekhein" dabane par.
  final ScrollController _scroll = ScrollController();
  final List<ProductItem> _products = [];
  int _prodPage = 0;
  bool _prodMore = true;
  bool _prodLoading = false;
  bool _prodFailed = false;
  int _prodSeq = 0;

  Future<void>? _autoDone;

  /// App khulte waqt: permission pehle se ho to location khud update. Permission nahi poochta,
  /// aur haath se chuna hua area nahi badalta.
  Future<void> _autoLocate() async {
    bool manual() => Api.areaChosen && !Api.areaByGps;
    try {
      await Future<void>.delayed(Duration.zero);
      if (!mounted) return;
      final state = AppScope.read(context);
      if (manual() || !await Geolocator.isLocationServiceEnabled()) return;
      final perm = await Geolocator.checkPermission();
      if (perm != LocationPermission.always && perm != LocationPermission.whileInUse) return;
      final pos = await bestPosition();
      await Api.saveLocationLocal(pos.latitude, pos.longitude);
      final r = await Api.sendLocation(pos.latitude, pos.longitude);
      if (manual() || r.suggestedArea.isEmpty) return;
      if (r.suggestedArea == Api.area && r.placeName == Api.placeName) return;
      await state.setArea(r.suggestedArea, place: r.placeName, gps: true);
    } catch (_) {
      // GPS / net na ho to purana area hi rahe
    }
  }

  @override
  void initState() {
    super.initState();
    _autoDone = _autoLocate();
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  /// `reset` = shuru se (area / login badalne ya pull-to-refresh par).
  Future<void> _loadMoreProducts({bool reset = false}) async {
    if (reset) {
      _prodSeq++;
      _prodPage = 0;
      _prodMore = true;
      _prodLoading = false;
      _prodFailed = false;
    }
    if (_prodLoading || !_prodMore) return;
    final seq = _prodSeq;
    setState(() {
      _prodLoading = true;
      _prodFailed = false;
    });
    try {
      final r = await Api.products(const ProductQuery(sort: 'popular'), page: _prodPage + 1, perPage: kHomeProductsPage);
      if (!mounted || seq != _prodSeq) return;
      setState(() {
        if (reset || _prodPage == 0) _products.clear();
        _products.addAll(r.products);
        _prodPage = r.page;
        _prodMore = r.hasMore && r.products.isNotEmpty;
        _prodLoading = false;
      });
    } catch (_) {
      if (!mounted || seq != _prodSeq) return;
      setState(() {
        _prodLoading = false;
        _prodFailed = true;
      });
    }
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final st = AppScope.of(context);
    final key = '${st.customer?.id}|${st.areaVersion}';
    if (key != _key) {
      _key = key;
      _master = null;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _load();
      });
    }
  }

  Future<void> _load() async {
    final seq = ++_seq;
    setState(() {
      _error = null;
      if (_data == null) {
        _loading = true;
      } else {
        _refreshing = true;
      }
    });
    HomeData? fresh;
    ApiException? err;
    try {
      fresh = await Api.home(master: _master);
    } on ApiException catch (e) {
      err = e;
    } catch (_) {
      err = ApiException(trx('Something went wrong. Please try again.'), 0);
    }
    if (!mounted || seq != _seq) return;
    HomeData? shown = fresh ?? _data;
    if (fresh == null && err != null && err.isNetwork && shown == null) {
      shown = await Api.cachedHome(); // net band + app naya khula: aakhri save kiya hua Home
      if (!mounted || seq != _seq) return;
    }
    setState(() {
      _loading = false;
      _refreshing = false;
      _data = shown;
      _error = (fresh == null && shown == null) ? err : null;
    });
    if (fresh == null && shown != null && err != null && !err.isNetwork) {
      AppScope.read(context).say(err.message);
    }
    if (fresh != null) {
      _maybePromptArea(fresh);
      _loadMoreProducts(reset: true);
    }
  }

  /// Pehli dafa (aur area na ho) to area picker khud khul jaye; dobara zabardasti nahi.
  Future<void> _maybePromptArea(HomeData d) async {
    if (_promptChecked) return;
    _promptChecked = true;
    await _autoDone;
    if (!mounted) return;
    if (Api.areaPrompted || Api.areaChosen || d.area.isNotEmpty) return;
    Api.markAreaPrompted();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) showAreaPicker(context);
    });
  }

  void _openBanner(BannerItem b) {
    final a = b.action;
    if (a.type == 'url' && a.url.isNotEmpty) {
      openUrl(a.relative ? Api.absUrl(a.url) : a.url);
    } else if (a.type == 'store' && a.storeId > 0) {
      openStore(context, a.storeId);
    } else if (a.type == 'stores') {
      AppScope.read(context).openStores(a.params);
    }
  }

  /// Product (offers / recently viewed) dabane par uska poora page (Phase C6).
  void _openProduct(ProductCard p) => openProduct(context, p.id, preview: p);

  void _openMaster(int? id) {
    _master = id;
    _load();
  }

  Future<void> _copy(String code) async {
    await Clipboard.setData(ClipboardData(text: code));
    if (mounted) AppScope.read(context).say('Code "$code" copied.');
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final d = _data;
    Widget body;
    if (_loading && d == null) {
      body = const _HomeSkeleton();
    } else if (d == null) {
      body = EmptyState(
        icon: _error != null && _error!.isNetwork ? Icons.wifi_off_rounded : Icons.error_outline_rounded,
        title: context.tr('Could not open home'),
        message: context.tr(_error?.message ?? 'Please try again.'),
        action: FilledButton(onPressed: _load, child: Text(context.tr('Try again'))),
      );
    } else {
      body = _content(context, state, d);
    }
    return Stack(
      children: [
        RefreshIndicator(onRefresh: _load, color: kOrange, child: body),
        if (_refreshing) const Positioned(top: 0, left: 0, right: 0, child: LinearProgressIndicator(minHeight: 3)),
      ],
    );
  }

  Widget _content(BuildContext context, AppState state, HomeData d) {
    final scale = MediaQuery.textScalerOf(context).scale(1.0).clamp(1.0, 1.3).toDouble() * (context.isUrdu ? 1.25 : 1.0); // Nastaliq ko zyada unchai
    final name = state.customer?.firstName;
    return ListView(
      controller: _scroll,
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.only(bottom: 28),
      children: [
        ContentWidth(
          maxWidth: 720,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _LocationHeader(
                area: d.area,
                chosen: Api.areaChosen,
                hasLocation: d.hasLocation,
                greeting: name == null ? context.tr('Assalam o Alaikum!') : context.tr('Assalam o Alaikum, {x}!').replaceAll('{x}', name),
                onTap: () => showAreaPicker(context),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 4, 16, 0),
                child: _SearchBar(onTap: () => openSearch(context)),
              ),
              HomeOrderBlock(refreshToken: identityHashCode(d)),
              if (d.banners.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(top: 14),
                  child: BannerCarousel(banners: d.banners, onTap: _openBanner),
                ),
              if (d.banners.isNotEmpty || d.stores.isNotEmpty) const _TrustRow(),
              if (d.categories.isNotEmpty) ...[
                if (d.selectedMaster != null)
                  Padding(
                    padding: const EdgeInsetsDirectional.fromSTEB(8, 12, 16, 0),
                    child: Row(
                      children: [
                        TextButton.icon(
                          onPressed: () => _openMaster(null),
                          icon: const Icon(Icons.arrow_back_rounded, size: 18),
                          label: Text(context.tr('All categories')),
                        ),
                        Expanded(
                          child: Text(d.selectedMasterName,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              textAlign: TextAlign.end,
                              style: headingStyle(size: 16)),
                        ),
                      ],
                    ),
                  )
                else
                  SectionHeader(title: context.tr('Categories')),
                SizedBox(
                  height: 100 * scale,
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    itemCount: d.categories.length,
                    separatorBuilder: (_, __) => const SizedBox(width: 10),
                    itemBuilder: (_, i) => _CategoryTileView(
                      tile: d.categories[i],
                      onTap: () => d.categories[i].isMaster
                          ? _openMaster(d.categories[i].id)
                          : state.openStores({'category': '${d.categories[i].id}'}),
                    ),
                  ),
                ),
              ],
              if (d.storeTypes.isNotEmpty) ...[
                SectionHeader(title: context.tr('Store types')),
                SizedBox(
                  height: 44 * scale,
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    itemCount: d.storeTypes.length + 1,
                    separatorBuilder: (_, __) => const SizedBox(width: 8),
                    itemBuilder: (_, i) {
                      if (i == 0) {
                        return AppChip(label: context.tr('\u{1F3EC} All stores'), onTap: () => state.openStores());
                      }
                      final t = d.storeTypes[i - 1];
                      return AppChip(
                        label: '${t.icon} ${t.name}'.trim(),
                        onTap: () => state.openStores({'type': '${t.id}'}),
                      );
                    },
                  ),
                ),
              ],
              if (d.delivery.freeEnabled && d.delivery.freeThreshold > 0)
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
                  child: _FreeDeliveryStrip(threshold: d.delivery.freeThreshold),
                ),
              SectionHeader(
                title: d.hasLocation ? context.tr('Stores near you') : context.tr('Stores'),
                action: d.stores.isEmpty ? null : context.tr('See all'),
                onAction: () => state.openStores(),
              ),
              if (d.stores.isEmpty)
                _NoStores(data: d, onChangeArea: () => showAreaPicker(context))
              else
                StoreRows(stores: d.stores, onTap: (st) => openStore(context, st.id, preview: st)),
              if (d.stores.isNotEmpty && d.storesOutsideCount > 0)
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 0),
                  child: Text(
                    context.tr('{x} more stores in other areas.').replaceAll('{x}', '${d.storesOutsideCount}'),
                    style: const TextStyle(color: kMuted, fontSize: 13),
                  ),
                ),
              FavoriteStoresStrip(refreshToken: identityHashCode(d)),
              if (d.offers.isNotEmpty) ...[
                SectionHeader(
                  title: context.tr('Today\'s offers'),
                  action: context.tr('See all'),
                  onAction: () => Navigator.of(context)
                      .push<void>(MaterialPageRoute<void>(builder: (_) => const OffersScreen())),
                ),
                _ProductRow(items: d.offers, onTap: _openProduct),
              ],
              if (d.coupons.isNotEmpty) ...[
                SectionHeader(
                  title: context.tr('Coupons for you'),
                  action: context.tr('See all'),
                  onAction: () => Navigator.of(context)
                      .push<void>(MaterialPageRoute<void>(builder: (_) => const CouponsScreen())),
                ),
                SizedBox(
                  height: 104 * scale,
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    itemCount: d.coupons.length,
                    separatorBuilder: (_, __) => const SizedBox(width: 10),
                    itemBuilder: (_, i) => _CouponCard(coupon: d.coupons[i], onCopy: _copy),
                  ),
                ),
              ],
              if (d.recentlyViewed.isNotEmpty) ...[
                SectionHeader(title: context.tr('Recently viewed')),
                _ProductRow(items: d.recentlyViewed, onTap: _openProduct),
              ],
              _productsSection(context),
            ],
          ),
        ),
      ],
    );
  }

  /// Neeche ke products: chhote card, ek row mein 3.
  Widget _productsSection(BuildContext context) {
    if (_products.isEmpty && !_prodLoading && !_prodFailed) return const SizedBox.shrink();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SectionHeader(title: context.tr('Most viewed')),
        if (_products.isEmpty && _prodLoading)
          const _ProductsSkeleton()
        else if (_products.isEmpty && _prodFailed)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Row(
              children: [
                Expanded(child: Text(context.tr('Could not load products.'), style: TextStyle(color: kMuted))),
                TextButton(onPressed: () => _loadMoreProducts(reset: true), child: Text(context.tr('Try again'))),
              ],
            ),
          )
        else
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: LayoutBuilder(builder: (context, c) {
              final tile = ProductTinyCard.tileWidth(c.maxWidth);
              return GridView.builder(
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                padding: EdgeInsets.zero,
                gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: ProductTinyCard.columns,
                  mainAxisSpacing: ProductTinyCard.spacing,
                  crossAxisSpacing: ProductTinyCard.spacing,
                  mainAxisExtent: ProductTinyCard.extentFor(context, tile),
                ),
                itemCount: _products.length,
                itemBuilder: (_, i) {
                  final it = _products[i];
                  return ProductTinyCard(
                    item: it,
                    onTap: () => _openProduct(it.card),
                    onAdd: () => addProductToCart(context, card: it.card, stock: it.stock),
                  );
                },
              );
            }),
          ),
        if (_products.isNotEmpty && _prodLoading)
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 16),
            child: Center(child: SizedBox(width: 24, height: 24, child: CircularProgressIndicator(strokeWidth: 2.5))),
          ),
        if (_products.isNotEmpty && !_prodLoading && (_prodMore || _prodFailed))
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 0),
            child: Column(
              children: [
                if (_prodFailed)
                  Padding(
                    padding: EdgeInsets.only(bottom: 6),
                    child: Text(context.tr('Could not load products. Please try again.'), style: TextStyle(color: kMuted, fontSize: 13)),
                  ),
                SizedBox(
                  width: double.infinity,
                  child: OutlinedButton.icon(
                    onPressed: _loadMoreProducts,
                    icon: const Icon(Icons.expand_more_rounded),
                    label: Text(context.tr('See more products')),
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

class _ProductsSkeleton extends StatelessWidget {
  const _ProductsSkeleton();

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: LayoutBuilder(builder: (context, c) {
        final tile = ProductTinyCard.tileWidth(c.maxWidth);
        final h = ProductTinyCard.extentFor(context, tile);
        return SkeletonScope(
          child: Wrap(
            spacing: ProductTinyCard.spacing,
            runSpacing: ProductTinyCard.spacing,
            children: [for (var i = 0; i < 6; i++) SkeletonBox(width: tile, height: h, radius: 14)],
          ),
        );
      }),
    );
  }
}

// ---------------------------------------------------------------- chhote hisse

class _LocationHeader extends StatelessWidget {
  final String area;
  final bool chosen;
  final bool hasLocation;
  final String greeting;
  final VoidCallback onTap;
  const _LocationHeader(
      {required this.area, required this.chosen, required this.hasLocation, required this.greeting, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final place = hasLocation ? Api.placeName : '';
    final label = place.isNotEmpty
        ? place // GPS wali asal jagah
        : (area.isNotEmpty ? area : (chosen ? context.tr('All areas') : context.tr('Choose area')));
    final showArea = place.isNotEmpty && area.isNotEmpty && area.toLowerCase() != place.toLowerCase();
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(greeting,
              maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: kMuted, fontSize: 13.5)),
          const SizedBox(height: 2),
          InkWell(
            onTap: onTap,
            borderRadius: BorderRadius.circular(10),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(
                children: [
                  const Icon(Icons.location_on_rounded, color: kOrange, size: 22),
                  const SizedBox(width: 4),
                  Flexible(
                    child: Text(label,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: headingStyle(size: 21)),
                  ),
                  const Icon(Icons.keyboard_arrow_down_rounded, color: kOrangeDark),
                  if (hasLocation) ...[
                    const SizedBox(width: 6),
                    const Icon(Icons.my_location_rounded, size: 16, color: kGreen),
                  ],
                ],
              ),
            ),
          ),
          if (showArea)
            Padding(
              padding: const EdgeInsets.only(left: 26),
              child: Text('${context.tr('Stores in')} $area',
                  maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: kMuted, fontSize: 12.5)),
            ),
        ],
      ),
    );
  }
}

class _SearchBar extends StatelessWidget {
  final VoidCallback onTap;
  const _SearchBar({required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.white,
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Container(
          height: 50,
          padding: const EdgeInsets.symmetric(horizontal: 14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: kBorder),
          ),
          child: Row(
            children: [
              Icon(Icons.search_rounded, color: kMuted),
              SizedBox(width: 10),
              Expanded(
                child: Text(context.tr('Search stores or items'),
                    maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(color: kMuted, fontSize: 15)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _TrustRow extends StatelessWidget {
  const _TrustRow();

  @override
  Widget build(BuildContext context) {
    Widget pill(IconData icon, String text, {VoidCallback? onTap}) => Material(
          color: Colors.white,
          shape: const StadiumBorder(side: BorderSide(color: kBorder)),
          child: InkWell(
            customBorder: const StadiumBorder(),
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(icon, size: 17, color: kGreen),
                  const SizedBox(width: 6),
                  Text(text, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: kInk)),
                ],
              ),
            ),
          ),
        );
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 16),
        child: Row(
          children: [
            pill(Icons.payments_outlined, context.tr('Cash on delivery')),
            const SizedBox(width: 8),
            pill(Icons.route_rounded, context.tr('Live order tracking')),
            const SizedBox(width: 8),
            pill(Icons.support_agent_rounded, context.tr('Help and support'),
                onTap: () => Navigator.of(context)
                    .push<void>(MaterialPageRoute<void>(builder: (_) => const HelpScreen()))),
          ],
        ),
      ),
    );
  }
}

class _FreeDeliveryStrip extends StatelessWidget {
  final double threshold;
  const _FreeDeliveryStrip({required this.threshold});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(color: kGreenSoft, borderRadius: BorderRadius.circular(12)),
      child: Row(
        children: [
          const Icon(Icons.delivery_dining_rounded, color: kGreen),
          const SizedBox(width: 8),
          Expanded(
            child: Text(context.tr('Free delivery on orders above {x}').replaceAll('{x}', rs(threshold)),
                style: const TextStyle(color: kGreen, fontWeight: FontWeight.w800, fontSize: 13.5)),
          ),
        ],
      ),
    );
  }
}

class _CategoryTileView extends StatelessWidget {
  final CategoryTile tile;
  final VoidCallback onTap;
  const _CategoryTileView({required this.tile, required this.onTap});

  static const _tones = [
    kOrangeSoft,
    kGreenSoft,
    Color(0xFFEAF2FF),
    Color(0xFFFFF4D6),
    Color(0xFFFCE8F1),
    Color(0xFFEFE9FF),
    Color(0xFFE4F6F8),
    Color(0xFFF1F1EA),
  ];

  @override
  Widget build(BuildContext context) {
    final bg = _tones[(tile.tone - 1).clamp(0, _tones.length - 1).toInt()];
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: SizedBox(
        width: 76,
        child: Column(
          children: [
            Container(
              width: 62,
              height: 62,
              alignment: Alignment.center,
              decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(18)),
              child: Text(tile.icon.isEmpty ? '🛍️' : tile.icon, style: const TextStyle(fontSize: 28)),
            ),
            const SizedBox(height: 6),
            Text(tile.name,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: kInk, height: 1.15)),
          ],
        ),
      ),
    );
  }
}

class _CouponCard extends StatelessWidget {
  final CouponItem coupon;
  final Future<void> Function(String) onCopy;
  const _CouponCard({required this.coupon, required this.onCopy});

  @override
  Widget build(BuildContext context) {
    final c = coupon;
    final until = c.validUntil.length >= 10 ? dateText(c.validUntil.substring(0, 10)) : '';
    final rule = [
      if (c.minOrder > 0) context.tr('above {x}').replaceAll('{x}', rs(c.minOrder)),
      if (c.firstOrderOnly) context.tr('on first order'),
      if (c.storeName.isNotEmpty) c.storeName,
      if (until.isNotEmpty) 'until $until',
    ].join(' - ');
    return SizedBox(
      width: 232,
      child: AppCard(
      padding: const EdgeInsets.all(12),
      borderColor: kGreen.withValues(alpha: 0.35),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(c.label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontWeight: FontWeight.w900, color: kGreen, fontSize: 16)),
          if (rule.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: Text(rule,
                  maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: kMuted, fontSize: 12)),
            ),
          const Spacer(),
          InkWell(
            onTap: () => onCopy(c.code),
            borderRadius: BorderRadius.circular(8),
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
              decoration: BoxDecoration(color: kGreenSoft, borderRadius: BorderRadius.circular(8)),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Flexible(
                    child: Text(c.code,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontWeight: FontWeight.w900, letterSpacing: 0.6, color: kInk)),
                  ),
                  const SizedBox(width: 6),
                  const Icon(Icons.copy_rounded, size: 15, color: kGreen),
                ],
              ),
            ),
          ),
        ],
      ),
      ),
    );
  }
}

class _ProductRow extends StatelessWidget {
  final List<ProductCard> items;
  final void Function(ProductCard) onTap;
  const _ProductRow({required this.items, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: ProductMiniCard.heightFor(context),
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 16),
        itemCount: items.length,
        separatorBuilder: (_, __) => const SizedBox(width: 10),
        itemBuilder: (_, i) => ProductMiniCard(product: items[i], onTap: () => onTap(items[i])),
      ),
    );
  }
}

class _NoStores extends StatelessWidget {
  final HomeData data;
  final VoidCallback onChangeArea;
  const _NoStores({required this.data, required this.onChangeArea});

  @override
  Widget build(BuildContext context) {
    final hasArea = data.area.isNotEmpty;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: AppCard(
        padding: const EdgeInsets.all(20),
        child: Column(
          children: [
            const CircleAvatar(
                radius: 30,
                backgroundColor: kOrangeSoft,
                child: Icon(Icons.storefront_outlined, size: 30, color: kOrange)),
            const SizedBox(height: 12),
            Text(hasArea ? context.tr('No stores in this area yet') : context.tr('No stores yet'),
                textAlign: TextAlign.center,
                style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16, color: kInk)),
            const SizedBox(height: 4),
            Text(
              data.storesOutsideCount > 0
                  ? context.tr('There are {x} stores in other areas. Try changing your area.').replaceAll('{x}', '${data.storesOutsideCount}')
                  : context.tr('Please check again later.'),
              textAlign: TextAlign.center,
              style: const TextStyle(color: kMuted),
            ),
            const SizedBox(height: 14),
            OutlinedButton(onPressed: onChangeArea, child: Text(context.tr('Change area'))),
          ],
        ),
      ),
    );
  }
}

/// Home ka dhundla (loading) roop - asli layout jaisa.
class _HomeSkeleton extends StatelessWidget {
  const _HomeSkeleton();

  @override
  Widget build(BuildContext context) {
    return ListView(
      physics: const NeverScrollableScrollPhysics(),
      padding: const EdgeInsets.all(16),
      children: const [
        ContentWidth(
          maxWidth: 720,
          child: SkeletonScope(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SkeletonBox(width: 120, height: 14),
                SizedBox(height: 8),
                SkeletonBox(width: 200, height: 24),
                SizedBox(height: 14),
                SkeletonBox(width: double.infinity, height: 50, radius: 14),
                SizedBox(height: 16),
                SkeletonBox(width: double.infinity, height: 120, radius: 16),
                SizedBox(height: 18),
                Row(
                  children: [
                    SkeletonBox(width: 62, height: 62, radius: 18),
                    SizedBox(width: 14),
                    SkeletonBox(width: 62, height: 62, radius: 18),
                    SizedBox(width: 14),
                    SkeletonBox(width: 62, height: 62, radius: 18),
                    SizedBox(width: 14),
                    SkeletonBox(width: 62, height: 62, radius: 18),
                  ],
                ),
                SizedBox(height: 20),
                SkeletonBox(width: double.infinity, height: 92, radius: 16),
                SizedBox(height: 10),
                SkeletonBox(width: double.infinity, height: 92, radius: 16),
                SizedBox(height: 10),
                SkeletonBox(width: double.infinity, height: 92, radius: 16),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
