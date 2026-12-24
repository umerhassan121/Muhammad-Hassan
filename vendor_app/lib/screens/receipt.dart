import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:url_launcher/url_launcher.dart';

import '../theme.dart';
import '../utils.dart';
import '../widgets/entry_ui.dart';
import 'counter_history.dart';

/// Counter sale ki receipt: PDF share, WhatsApp, print (80mm) aur nayi sale.
class ReceiptScreen extends StatelessWidget {
  const ReceiptScreen({super.key, required this.sale, this.shopName = '', this.phone = '', this.fresh = false});

  final Map<String, dynamic> sale;
  final String shopName, phone;
  final bool fresh; // abhi save hui: "Nayi sale" button

  List<Map<String, dynamic>> get _items => listOfMaps(sale['items']);
  String get _customer => sale['customer'] is Map ? '${(sale['customer'] as Map)['name']}' : 'Walk-in';

  /// PDF ka standard font sirf English likhta hai; baqi harf "?" bante hain.
  static String _latin(String v) => String.fromCharCodes(v.runes.map((r) => r < 256 ? r : 63));

  Future<List<int>> _pdfBytes() async {
    final doc = pw.Document();
    pw.Widget line(String a, String b, {bool bold = false}) {
      final style = pw.TextStyle(fontSize: bold ? 12 : 9, fontWeight: bold ? pw.FontWeight.bold : null);
      return pw.Row(mainAxisAlignment: pw.MainAxisAlignment.spaceBetween, children: [
        pw.Expanded(child: pw.Text(_latin(a), style: style)),
        pw.SizedBox(width: 6),
        pw.Text(_latin(b), style: style),
      ]);
    }

    doc.addPage(pw.Page(
      pageFormat: PdfPageFormat.roll80,
      margin: const pw.EdgeInsets.all(10),
      build: (_) => pw.Column(crossAxisAlignment: pw.CrossAxisAlignment.stretch, children: [
        if (shopName.isNotEmpty)
          pw.Text(_latin(shopName),
              textAlign: pw.TextAlign.center, style: pw.TextStyle(fontSize: 14, fontWeight: pw.FontWeight.bold)),
        line('Sale #${sale['sale_no']}', dateTimeText('${sale['created_at']}')),
        line('Customer', _customer),
        if (sale['cancelled'] == true) pw.Text('CANCELLED', textAlign: pw.TextAlign.center),
        pw.Divider(),
        for (final i in _items) ...[
          pw.Text(_latin('${i['name']}'), style: const pw.TextStyle(fontSize: 10)),
          line('${plainNum(toD(i['qty']))} x ${rs(i['price'])}', rs(i['total'])),
        ],
        pw.Divider(),
        if (toD(sale['discount']) > 0) line('Discount', rs(sale['discount'])),
        line('Total', rs(sale['total']), bold: true),
        line('Payment', '${sale['payment_method']}'),
        line('Wasool', rs(sale['paid'])),
        pw.SizedBox(height: 8),
        pw.Text('Shukriya!', textAlign: pw.TextAlign.center),
      ]),
    ));
    return doc.save();
  }

  Future<void> _guard(BuildContext context, Future<void> Function() job) async {
    final messenger = ScaffoldMessenger.of(context);
    try {
      await job();
    } catch (_) {
      messenger.showSnackBar(const SnackBar(content: Text('Nahi ho saka. Dobara koshish karein.')));
    }
  }

  Future<void> _share() async {
    final bytes = await _pdfBytes();
    await Printing.sharePdf(bytes: Uint8List.fromList(bytes), filename: 'sale-${sale['sale_no']}.pdf');
  }

  Future<void> _print() => Printing.layoutPdf(
        name: 'sale-${sale['sale_no']}',
        format: PdfPageFormat.roll80,
        onLayout: (_) async => Uint8List.fromList(await _pdfBytes()),
      );

  Future<void> _whatsapp() async {
    var number = phone.replaceAll(RegExp(r'[^0-9]'), '');
    if (number.startsWith('00')) {
      number = number.substring(2);
    } else if (number.startsWith('0')) {
      number = '92${number.substring(1)}'; // Pakistan ka local number
    }
    final text = [if (shopName.isNotEmpty) shopName, receiptText(sale)].join('\n');
    final ok = await launchUrl(Uri.parse('https://wa.me/$number?text=${Uri.encodeComponent(text)}'),
        mode: LaunchMode.externalApplication);
    if (!ok) throw Exception('whatsapp');
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Receipt')),
      body: ListView(padding: const EdgeInsets.all(12), children: [
        if (fresh) ...[
          const Icon(Icons.check_circle, size: 64, color: kOk),
          const Padding(
              padding: EdgeInsets.only(top: 4, bottom: 12),
              child: Text('Sale save ho gayi', textAlign: TextAlign.center, style: TextStyle(fontWeight: FontWeight.w800, fontSize: 18))),
        ],
        SectionCard(icon: Icons.receipt_long_outlined, title: 'Sale #${sale['sale_no']}', children: [
          Text('${dateTimeText('${sale['created_at']}')}  -  $_customer', style: const TextStyle(color: kMuted)),
          if (sale['cancelled'] == true)
            const Text('CANCELLED', style: TextStyle(color: kBad, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          for (final i in _items)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(children: [
                Expanded(child: Text('${i['name']}\n${plainNum(toD(i['qty']))} x ${rs(i['price'])}')),
                Text(rs(i['total']), style: const TextStyle(fontWeight: FontWeight.w700)),
              ]),
            ),
          const Divider(),
          if (toD(sale['discount']) > 0) Text('Discount: ${rs(sale['discount'])}'),
          Text('Payment: ${sale['payment_method']} (wasool ${rs(sale['paid'])})'),
          const SizedBox(height: 8),
          TotalBox(label: 'Total', amount: toD(sale['total'])),
        ]),
        FilledButton.icon(
            onPressed: () => _guard(context, _whatsapp), icon: const Icon(Icons.chat_outlined), label: const Text('WhatsApp')),
        const SizedBox(height: 8),
        Row(children: [
          Expanded(
              child: OutlinedButton.icon(
                  onPressed: () => _guard(context, _share),
                  icon: const Icon(Icons.picture_as_pdf_outlined),
                  label: const Text('PDF share'))),
          const SizedBox(width: 8),
          Expanded(
              child: OutlinedButton.icon(
                  onPressed: () => _guard(context, _print), icon: const Icon(Icons.print_outlined), label: const Text('Print'))),
        ]),
        if (fresh) ...[
          const SizedBox(height: 8),
          FilledButton.tonalIcon(
              onPressed: () => Navigator.pop(context), icon: const Icon(Icons.add), label: const Text('Nayi sale')),
        ],
      ]),
    );
  }
}
