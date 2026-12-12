import 'package:flutter/material.dart';

import '../services/api.dart';
import '../theme.dart';
import '../l10n/strings.dart';

/// Internet / server se rabta na ho to screen ke upar patti (purana data dikhta rehta hai).
/// `Api.offline` kisi bhi kamyab request par khud band ho jata hai; 'Retry' dabane par [onRetry] chalta hai.
class OfflineBanner extends StatelessWidget {
  final VoidCallback? onRetry;
  const OfflineBanner({super.key, this.onRetry});

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<bool>(
      valueListenable: Api.offline,
      builder: (context, off, _) {
        if (!off) return const SizedBox.shrink();
        return Material(
          color: kWarnSoft,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
            child: Row(
              children: [
                const Icon(Icons.wifi_off_rounded, size: 18, color: kWarnDark),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(trx('No internet connection - showing older data'),
                      style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: kWarnDark)),
                ),
                if (onRetry != null)
                  TextButton(
                    onPressed: onRetry,
                    style: TextButton.styleFrom(
                      minimumSize: const Size(48, 48),
                      padding: const EdgeInsets.symmetric(horizontal: 10),
                      foregroundColor: kWarnDark,
                    ),
                    child: Text(trx('Retry'), style: TextStyle(fontWeight: FontWeight.w800)),
                  ),
              ],
            ),
          ),
        );
      },
    );
  }
}
