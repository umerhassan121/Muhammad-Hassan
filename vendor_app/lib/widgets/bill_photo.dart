import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../services/photo.dart';

/// Camera / gallery se bill ki photo, compress karke. Cancel par null.
Future<String?> pickBillPhoto(BuildContext context) async {
  FocusScope.of(context).unfocus();
  final messenger = ScaffoldMessenger.of(context);
  final source = await showModalBottomSheet<ImageSource>(
    context: context,
    builder: (ctx) => SafeArea(
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        ListTile(
            leading: const Icon(Icons.photo_camera_outlined),
            title: const Text('Camera'),
            onTap: () => Navigator.pop(ctx, ImageSource.camera)),
        ListTile(
            leading: const Icon(Icons.photo_library_outlined),
            title: const Text('Gallery'),
            onTap: () => Navigator.pop(ctx, ImageSource.gallery)),
      ]),
    ),
  );
  if (source == null) return null;
  try {
    final path = await PhotoService.pick(source);
    if (path == null) return null;
    return (await PhotoService.compress(path)).file.path;
  } on PhotoException catch (e) {
    messenger.showSnackBar(SnackBar(content: Text(e.message)));
    return null;
  }
}
