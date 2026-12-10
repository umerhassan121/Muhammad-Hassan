import 'package:flutter/material.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import 'empty_state.dart';
import 'notice_card.dart';
import 'offline_banner.dart';
import 'skeleton.dart';

/// Phase V-B: har naye screen ka common dhancha - loading (skeleton), error + "Dobara", offline patti,
/// pull-to-refresh. [builder] ko scrollable (ListView) wapas dena hai; refresh khud lag jata hai.
class LoadView<T> extends StatefulWidget {
  final Future<T> Function() loader;
  final Widget Function(BuildContext context, T data, Future<void> Function() reload) builder;
  final int skeletonCount;

  const LoadView({super.key, required this.loader, required this.builder, this.skeletonCount = 5});

  @override
  State<LoadView<T>> createState() => LoadViewState<T>();
}

class LoadViewState<T> extends State<LoadView<T>> {
  T? _data;
  String? _error;
  bool _loading = true;
  int _seq = 0;

  /// Bahar se bhi dobara load karwane ke liye (GlobalKey se).
  Future<void> reload() => _load(silent: _data != null);

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load({bool silent = false}) async {
    final seq = ++_seq;
    if (!silent && !_loading) setState(() => _loading = true);
    final st = AppScope.read(context);
    try {
      final d = await widget.loader();
      if (!mounted || seq != _seq) return;
      setState(() {
        _data = d;
        _error = null;
        _loading = false;
      });
    } on ApiException catch (e) {
      if (!mounted || seq != _seq) return;
      if (await st.handleApiError(e)) return;
      setState(() {
        _error = e.message;
        _loading = false;
      });
    } catch (_) {
      if (!mounted || seq != _seq) return;
      setState(() {
        _error = 'Kuch masla aa gaya. Dobara koshish karein.';
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final d = _data;
    if (d == null) {
      if (_loading) {
        return ListView(
          padding: const EdgeInsets.all(12),
          children: [SkeletonList(count: widget.skeletonCount, height: 84)],
        );
      }
      return ListView(
        padding: const EdgeInsets.all(12),
        children: [
          EmptyState(
            icon: Icons.cloud_off,
            title: 'Load nahi hua',
            message: _error,
            action: FilledButton(onPressed: _load, child: const Text('Dobara koshish karein')),
          ),
        ],
      );
    }
    return Column(
      children: [
        OfflineBanner(onRetry: () => _load(silent: true)),
        if (_error != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
            child: NoticeCard(
              level: NoticeLevel.warn,
              icon: Icons.wifi_off,
              text: 'Taza data nahi aaya - purana dikh raha hai.',
              actionLabel: 'Dobara',
              onAction: () => _load(silent: true),
            ),
          ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: () => _load(silent: true),
            child: widget.builder(context, d, () => _load(silent: true)),
          ),
        ),
      ],
    );
  }
}

/// Screen par chhota sa message (SnackBar).
void showMsg(BuildContext context, String msg) {
  final m = ScaffoldMessenger.of(context);
  m.hideCurrentSnackBar();
  m.showSnackBar(SnackBar(content: Text(msg)));
}

/// Kisi bhi Navigator route ko AppScope ke saath kholo (baqi screens jaisa).
Future<T?> pushScoped<T>(BuildContext context, Widget screen) {
  final st = AppScope.read(context);
  return Navigator.of(context).push<T>(MaterialPageRoute<T>(
    builder: (_) => AppScope(state: st, child: screen),
  ));
}
