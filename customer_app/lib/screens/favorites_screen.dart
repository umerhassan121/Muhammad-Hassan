import 'package:flutter/material.dart';

import '../models/favorites.dart';
import '../models/home.dart';
import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../widgets/cart_actions.dart';
import '../widgets/content_width.dart';
import '../widgets/empty_state.dart';
import '../widgets/skeleton.dart';
import '../widgets/store_card.dart';
import '../widgets/wishlist_tile.dart';
import 'product_detail.dart';
import 'store_detail.dart';
import '../l10n/strings.dart';

/// Pasandida (Phase C12): do tab - Products (wishlist) aur Stores. Account tab se khulta hai.
/// Pull-to-refresh, skeleton, error + retry, khali halat. Dil dabane se item foran hat jata hai ('Wapas' se undo).
class FavoritesScreen extends StatelessWidget {
  /// 0 = Products, 1 = Stores.
  final int initialTab;
  const FavoritesScreen({super.key, this.initialTab = 0});

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    return DefaultTabController(
      length: 2,
      initialIndex: initialTab.clamp(0, 1).toInt(),
      child: Scaffold(
        appBar: AppBar(
          title: Text(trx('Favourites')),
          bottom: TabBar(
            labelColor: kOrangeDark,
            indicatorColor: kOrange,
            unselectedLabelColor: kMuted,
            tabs: [Tab(text: trx('Products')), Tab(text: trx('Stores'))],
          ),
        ),
        body: !state.loggedIn
            ? EmptyState(
                icon: Icons.favorite_border_rounded,
                title: trx('Please log in'),
                message: 'Log in to your account to see your favourites.',
                action: OutlinedButton(onPressed: () => Navigator.of(context).maybePop(), child: Text(trx('Back'))),
              )
            : const TabBarView(children: [_WishlistTab(), _FavoriteStoresTab()]),
      ),
    );
  }
}

// ---------------------------------------------------------------- products

class _WishlistTab extends StatefulWidget {
  const _WishlistTab();

  @override
  State<_WishlistTab> createState() => _WishlistTabState();
}

class _WishlistTabState extends State<_WishlistTab> with AutomaticKeepAliveClientMixin {
  List<WishlistItem> _items = [];
  int _hidden = 0;
  bool _loading = true;
  ApiException? _error;
  int _seq = 0;

  @override
  bool get wantKeepAlive => true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _load();
    });
  }

  /// `silent`: purani list dikhti rahe (undo / pull-to-refresh), skeleton nahi.
  Future<void> _load({bool silent = false}) async {
    final seq = ++_seq;
    if (!silent && _items.isEmpty) setState(() => _loading = true);
    WishlistData? fresh;
    ApiException? err;
    try {
      fresh = await Api.wishlist();
    } on ApiException catch (e) {
      err = e;
    } catch (_) {
      err = ApiException(trx('Something went wrong. Please try again.'), 0);
    }
    if (!mounted || seq != _seq) return;
    setState(() {
      _loading = false;
      if (fresh != null) {
        _items = fresh.items;
        _hidden = fresh.hiddenCount;
        _error = null;
      } else if (_items.isEmpty) {
        _error = err;
      }
    });
    if (fresh == null && _items.isNotEmpty && err != null && !err.authExpired) {
      AppScope.read(context).say(err.message);
    }
  }

  void _onHeart(WishlistItem it, bool saved) {
    if (saved) {
      _load(silent: true); // undo: item wapas list mein
    } else {
      setState(() => _items = _items.where((e) => e.card.id != it.card.id).toList());
    }
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final state = AppScope.read(context);
    Widget body;
    if (_loading) {
      body = const Padding(padding: EdgeInsets.all(16), child: SkeletonList(count: 5, height: 108));
    } else if (_error != null && _items.isEmpty) {
      final e = _error!;
      body = EmptyState(
        icon: e.isNetwork ? Icons.wifi_off_rounded : Icons.error_outline_rounded,
        title: 'Could not load favourites',
        message: e.message,
        action: FilledButton(onPressed: _load, child: Text(trx('Try again'))),
      );
    } else if (_items.isEmpty) {
      body = EmptyState(
        icon: Icons.favorite_border_rounded,
        title: 'No favourite products yet',
        message: _hidden > 0
            ? '$_hidden of your favourite products are currently unavailable.'
            : 'Tap the heart on any product to save it here.',
        action: FilledButton(
          onPressed: () {
            Navigator.of(context).popUntil((r) => r.isFirst);
            state.goTab(1);
          },
          child: Text(trx('Browse stores')),
        ),
      );
    } else {
      body = ListView.builder(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
        itemCount: _items.length + (_hidden > 0 ? 1 : 0),
        itemBuilder: (context, i) {
          if (i == _items.length) {
            return Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text('$_hidden more favourites are unavailable (removed by the store).',
                  textAlign: TextAlign.center, style: const TextStyle(color: kMuted, fontSize: 12.5)),
            );
          }
          final it = _items[i];
          return Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: WishlistTile(
              item: it,
              onTap: () => openProduct(context, it.card.id, preview: it.card),
              onAdd: () => addProductToCart(context, card: it.card, stock: it.maxQty),
              onFavoriteChanged: (saved) => _onHeart(it, saved),
            ),
          );
        },
      );
    }
    return RefreshIndicator(
      color: kOrange,
      onRefresh: () => _load(silent: true),
      child: ContentWidth(maxWidth: 720, child: body),
    );
  }
}

// ---------------------------------------------------------------- stores

class _FavoriteStoresTab extends StatefulWidget {
  const _FavoriteStoresTab();

  @override
  State<_FavoriteStoresTab> createState() => _FavoriteStoresTabState();
}

class _FavoriteStoresTabState extends State<_FavoriteStoresTab> with AutomaticKeepAliveClientMixin {
  List<StoreCard> _stores = [];
  bool _loading = true;
  ApiException? _error;
  int _seq = 0;

  @override
  bool get wantKeepAlive => true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _load();
    });
  }

  Future<void> _load({bool silent = false}) async {
    final seq = ++_seq;
    if (!silent && _stores.isEmpty) setState(() => _loading = true);
    FavoriteStoresData? fresh;
    ApiException? err;
    try {
      fresh = await Api.favoriteStores();
    } on ApiException catch (e) {
      err = e;
    } catch (_) {
      err = ApiException(trx('Something went wrong. Please try again.'), 0);
    }
    if (!mounted || seq != _seq) return;
    setState(() {
      _loading = false;
      if (fresh != null) {
        _stores = fresh.stores;
        _error = null;
      } else if (_stores.isEmpty) {
        _error = err;
      }
    });
    if (fresh == null && _stores.isNotEmpty && err != null && !err.authExpired) {
      AppScope.read(context).say(err.message);
    }
  }

  void _onHeart(StoreCard st, bool saved) {
    if (saved) {
      _load(silent: true);
    } else {
      setState(() => _stores = _stores.where((e) => e.id != st.id).toList());
    }
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final state = AppScope.read(context);
    Widget body;
    if (_loading) {
      body = const Padding(padding: EdgeInsets.all(16), child: SkeletonList(count: 4, height: 118));
    } else if (_error != null && _stores.isEmpty) {
      final e = _error!;
      body = EmptyState(
        icon: e.isNetwork ? Icons.wifi_off_rounded : Icons.error_outline_rounded,
        title: 'Could not load favourite stores',
        message: e.message,
        action: FilledButton(onPressed: _load, child: Text(trx('Try again'))),
      );
    } else if (_stores.isEmpty) {
      body = EmptyState(
        icon: Icons.storefront_outlined,
        title: trx('No favourite stores yet'),
        message: 'Tap the heart on any store to save it here.',
        action: FilledButton(
          onPressed: () {
            Navigator.of(context).popUntil((r) => r.isFirst);
            state.openStores();
          },
          child: Text(trx('Browse stores')),
        ),
      );
    } else {
      body = ListView.builder(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
        itemCount: _stores.length,
        itemBuilder: (context, i) {
          final st = _stores[i];
          return Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: StoreCardTile(
              store: st,
              onTap: () => openStore(context, st.id, preview: st),
              onFavoriteChanged: (saved) => _onHeart(st, saved),
            ),
          );
        },
      );
    }
    return RefreshIndicator(
      color: kOrange,
      onRefresh: () => _load(silent: true),
      child: ContentWidth(maxWidth: 720, child: body),
    );
  }
}
