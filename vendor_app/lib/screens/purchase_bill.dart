import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../theme.dart';
import '../utils.dart';
import '../widgets/bill_photo.dart';
import '../widgets/load_view.dart';

/// Ek purchase bill ki detail, PDF share ke saath.
class PurchaseBillScreen extends StatefulWidget {
  const PurchaseBillScreen({super.key, required this.billKey});

  final String billKey;

  @override
  State<PurchaseBillScreen> createState() => _PurchaseBillScreenState();
}

class _PurchaseBillScreenState extends State<PurchaseBillScreen> {
  bool _sharing = false;
  Future<Uint8List>? _photo;

  Future<void> _share() async {
    if (_sharing) return;
    final st = AppScope.read(context);
    setState(() => _sharing = true);
    try {
      final f = await Api.purchaseBillPdf(widget.billKey);
      await Share.shareXFiles([XFile.fromData(f.bytes, mimeType: f.mime, name: f.name)],
          fileNameOverrides: [f.name], text: 'Purchase bill');
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      st.toast(e.message);
    } catch (_) {
      st.toast('Could not share. Please try again.');
    } finally {
      if (mounted) setState(() => _sharing = false);
    }
  }

  Future<void> _addPhoto(Future<void> Function() reload) async {
    final path = await pickBillPhoto(context);
    if (path == null || !mounted) return;
    final st = AppScope.read(context);
    setState(() => _sharing = true);
    try {
      await Api.uploadBillPhoto(widget.billKey, File(path));
      st.toast('Photo lag gayi.');
      _photo = null;
      await reload();
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      st.toast(e.message);
    } finally {
      if (mounted) setState(() => _sharing = false);
    }
  }

  static String _qty(dynamic v) => toD(v).toStringAsFixed(3).replaceAll(RegExp(r'\.?0+$'), '');

  Widget _row(String label, String value) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          SizedBox(width: 100, child: Text(label, style: const TextStyle(color: kMuted))),
          Expanded(child: Text(value, style: const TextStyle(fontWeight: FontWeight.w700))),
        ]),
      );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Bill detail'), actions: [
        IconButton(
          tooltip: 'Share PDF',
          onPressed: _sharing ? null : _share,
          icon: _sharing
              ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
              : const Icon(Icons.picture_as_pdf_outlined),
        ),
      ]),
      body: LoadView<Map<String, dynamic>>(
        loader: () => Api.purchaseBill(widget.billKey),
        builder: (context, d, reload) {
          final b = asMap(d['bill']);
          final due = ((toD(b['total']) - toD(b['paid'])) * 100).round() / 100;
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.all(12),
            children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(children: [
                    _row('Supplier', s(b['supplier'])),
                    if (s(b['phone']).isNotEmpty) _row('Phone', s(b['phone'])),
                    if (s(b['address']).isNotEmpty) _row('Address', s(b['address'])),
                    if (s(b['bill_no']).isNotEmpty) _row('Bill number', s(b['bill_no'])),
                    _row('Date', dateText(s(b['date']))),
                    if (s(b['note']).isNotEmpty) _row('Note', s(b['note'])),
                  ]),
                ),
              ),
              Card(
                child: Column(children: [
                  for (final i in listOfMaps(b['items']))
                    ListTile(
                      title: Text(s(i['product'])),
                      subtitle: Text('${_qty(i['qty'])} x ${rs(i['unit_cost'])}'
                          '${toD(i['returned_qty']) > 0 ? '  -  returned ${_qty(i['returned_qty'])}' : ''}'),
                      trailing: Text(i['cancelled'] == true ? 'Cancelled' : rs(i['total'])),
                    ),
                ]),
              ),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(children: [
                    _row('Total', rs(b['total'])),
                    _row('Paid', rs(b['paid'])),
                    _row(due < 0 ? 'Extra paid' : 'Due', rs(due.abs())),
                  ]),
                ),
              ),
              if (b['has_photo'] == true)
                FutureBuilder(
                  future: _photo ??= Api.billPhoto(widget.billKey),
                  builder: (context, snap) => snap.hasData
                      ? InteractiveViewer(child: Image.memory(snap.data!))
                      : Padding(
                          padding: const EdgeInsets.all(16),
                          child: Center(
                              child: snap.hasError
                                  ? const Text('Photo load nahi hui.')
                                  : const CircularProgressIndicator())),
                ),
              OutlinedButton.icon(
                onPressed: _sharing ? null : () => _addPhoto(reload),
                icon: const Icon(Icons.add_a_photo_outlined),
                label: Text(b['has_photo'] == true ? 'Photo badlein' : 'Bill ki photo lagayein'),
              ),
            ],
          );
        },
      ),
    );
  }
}
