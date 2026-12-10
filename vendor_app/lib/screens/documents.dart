import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:share_plus/share_plus.dart';

import '../services/api.dart';
import '../services/app_state.dart';
import '../services/photo.dart';
import '../utils.dart';
import '../widgets/load_view.dart';

/// Step 9 (Part 2): store ke documents - status, upload (camera / gallery) aur dekhna.
Future<void> openDocumentsScreen(BuildContext context) => pushScoped<void>(context, const DocumentsScreen());

const _status = {'pending': 'Review mein', 'approved': 'Manzoor', 'rejected': 'Rad'};

class DocumentsScreen extends StatefulWidget {
  const DocumentsScreen({super.key});

  @override
  State<DocumentsScreen> createState() => _DocumentsScreenState();
}

class _DocumentsScreenState extends State<DocumentsScreen> {
  final _key = GlobalKey<LoadViewState<Map<String, dynamic>>>();
  bool _busy = false;

  Future<void> _upload(Map<String, dynamic> d) async {
    if (_busy) return;
    final st = AppScope.read(context);
    var number = s(d['number']);
    if (d['needs_num'] == true) {
      final c = TextEditingController(text: number);
      final v = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(s(d['label'])),
          content: TextField(controller: c, maxLength: 40, decoration: const InputDecoration(labelText: 'Number')),
          actions: [FilledButton(onPressed: () => Navigator.pop(ctx, c.text.trim()), child: const Text('Aage'))],
        ),
      );
      if (v == null) return;
      number = v;
    }
    var expiry = '';
    if (d['needs_exp'] == true) {
      if (!mounted) return;
      final first = DateTime.now().add(const Duration(days: 1));
      final day = await showDatePicker(
          context: context, helpText: 'Expiry date', initialDate: first, firstDate: first, lastDate: DateTime(first.year + 30));
      if (day == null) return;
      expiry = day.toIso8601String().substring(0, 10);
    }
    if (!mounted) return;
    final source = await showModalBottomSheet<ImageSource>(
      context: context,
      builder: (ctx) => SafeArea(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          ListTile(leading: const Icon(Icons.photo_camera), title: const Text('Camera'), onTap: () => Navigator.pop(ctx, ImageSource.camera)),
          ListTile(leading: const Icon(Icons.photo), title: const Text('Gallery'), onTap: () => Navigator.pop(ctx, ImageSource.gallery)),
        ]),
      ),
    );
    if (source == null) return;
    String? picked;
    String? small;
    try {
      picked = await PhotoService.pick(source);
      if (picked == null) return;
      if (mounted) setState(() => _busy = true);
      final photo = await PhotoService.compress(picked);
      small = photo.file.path;
      final r = await Api.documentUpload({'kind': d['kind'], 'number': number, 'expiry': expiry}, photo.file);
      st.toast(s(r['message']));
      _key.currentState?.reload();
    } on PhotoException catch (e) {
      st.toast(e.message);
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      st.toast(e.message);
    } finally {
      // ID jaise documents ki copy phone par na rahe
      await PhotoService.deleteIfOurs(picked);
      await PhotoService.deleteIfOurs(small);
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _view(Map<String, dynamic> d) async {
    final st = AppScope.read(context);
    try {
      final f = await Api.documentFile(toI(d['id']));
      if (!mounted) return;
      if (d['is_pdf'] == true) {
        await Share.shareXFiles([XFile.fromData(f.bytes, mimeType: f.mime, name: f.name)]);
      } else {
        await showDialog<void>(context: context, builder: (_) => Dialog(child: InteractiveViewer(child: Image.memory(f.bytes))));
      }
    } on ApiException catch (e) {
      if (await st.handleApiError(e)) return;
      st.toast(e.message);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Documents')),
        body: LoadView<Map<String, dynamic>>(
          key: _key,
          loader: Api.documents,
          builder: (context, data, reload) => RefreshIndicator(
            onRefresh: reload,
            child: ListView(padding: const EdgeInsets.all(16), children: [
              if (_busy) const LinearProgressIndicator(),
              for (final d in listOfMaps(data['items']))
                Card(
                  child: ListTile(
                    title: Text('${s(d['label'])}${d['required'] == true ? ' *' : ''}'),
                    subtitle: Text([
                      d['expired'] == true ? 'Expire ho gaya' : _status[s(d['status'])] ?? 'Upload nahi hua',
                      if (s(d['expiry']).isNotEmpty) 'Expiry: ${s(d['expiry'])}',
                      if (s(d['reason']).isNotEmpty) 'Wajah: ${s(d['reason'])}',
                    ].join('\n')),
                    onTap: toI(d['id']) > 0 ? () => _view(d) : null,
                    trailing: IconButton(icon: const Icon(Icons.upload_file), tooltip: 'Upload', onPressed: _busy ? null : () => _upload(d)),
                  ),
                ),
              const Text('* zaroori. PDF upload karni ho to web portal se karein.'),
            ]),
          ),
        ),
      );
}
