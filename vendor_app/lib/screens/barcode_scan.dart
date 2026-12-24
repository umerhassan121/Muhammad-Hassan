import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

/// Camera se ek barcode parho; screen wahi code wapas deti hai.
class BarcodeScanScreen extends StatefulWidget {
  /// Diya ho to screen khuli rehti hai: har code yahan jata hai, jawab (message) neeche dikhta hai.
  final String Function(String code)? onCode;

  const BarcodeScanScreen({super.key, this.onCode});

  @override
  State<BarcodeScanScreen> createState() => _BarcodeScanScreenState();
}

class _BarcodeScanScreenState extends State<BarcodeScanScreen> {
  bool _done = false;
  String _last = '';
  DateTime _lastAt = DateTime(0);
  String _message = 'Barcode camera ke samne karein.';

  void _onDetect(BarcodeCapture capture) {
    if (_done || !mounted) return;
    for (final b in capture.barcodes) {
      final code = b.rawValue?.trim() ?? '';
      if (code.isEmpty) continue;
      final add = widget.onCode;
      if (add == null) {
        _done = true;
        Navigator.pop(context, code);
        return;
      }
      // Packet camera ke samne rahe to dobara na gine: hatane ke 2 second baad hi wohi code phir chalega.
      final now = DateTime.now();
      final same = code == _last && now.difference(_lastAt) < const Duration(seconds: 2);
      _last = code;
      _lastAt = now;
      if (same) return;
      HapticFeedback.mediumImpact();
      setState(() => _message = add(code));
      return;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Scan barcode')),
      bottomNavigationBar: widget.onCode == null
          ? null
          : SafeArea(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(mainAxisSize: MainAxisSize.min, children: [
                  Text(_message, textAlign: TextAlign.center, style: const TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 8),
                  FilledButton(onPressed: () => Navigator.pop(context), child: const Text('Ho gaya')),
                ]),
              ),
            ),
      body: MobileScanner(
        onDetect: _onDetect,
        errorBuilder: (context, error) => Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Text(
              error.errorCode == MobileScannerErrorCode.permissionDenied
                  ? 'Camera permission is off. Allow Camera for this app in phone Settings, then try again. You can also search by name or serial.'
                  : 'Camera could not start. Go back and search by name or serial.',
              textAlign: TextAlign.center,
            ),
          ),
        ),
      ),
    );
  }
}
