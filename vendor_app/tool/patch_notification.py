"""Adds a separate sound for the "New orders" notification + the notification colour after `flutter create` (Phase V7).

Usage: python3 tool/patch_notification.py android

What it does:
  1. Copies tool/res/new_order.wav to android/app/src/main/res/raw/new_order.wav
     (the app creates the 'new_orders' channel with this sound: RawResourceAndroidNotificationSound in push.dart).
  2. res/raw/keep.xml: stops the release build (resource shrinker) from removing this sound as 'unused'.
  3. res/values/vendor_notification.xml: the blue notification colour.
  4. Default FCM notification colour in AndroidManifest.xml.

If anything is missing, it fails with a clear error instead of silently breaking the build.
"""
import os
import shutil
import sys

android_dir = sys.argv[1] if len(sys.argv) > 1 else 'android'
here = os.path.dirname(os.path.abspath(__file__))
src_wav = os.path.join(here, 'res', 'new_order.wav')
res = os.path.join(android_dir, 'app', 'src', 'main', 'res')
manifest = os.path.join(android_dir, 'app', 'src', 'main', 'AndroidManifest.xml')

if not os.path.exists(src_wav):
    sys.exit('tool/res/new_order.wav not found')
if not os.path.exists(manifest):
    sys.exit('AndroidManifest.xml not found: ' + manifest)

# 1) sound
raw = os.path.join(res, 'raw')
os.makedirs(raw, exist_ok=True)
shutil.copyfile(src_wav, os.path.join(raw, 'new_order.wav'))

# 2) protect from the shrinker
with open(os.path.join(raw, 'keep.xml'), 'w', encoding='utf-8') as f:
    f.write('<?xml version="1.0" encoding="utf-8"?>\n'
            '<resources xmlns:tools="http://schemas.android.com/tools" tools:keep="@raw/new_order" />\n')

# 3) colour
values = os.path.join(res, 'values')
os.makedirs(values, exist_ok=True)
with open(os.path.join(values, 'vendor_notification.xml'), 'w', encoding='utf-8') as f:
    f.write('<?xml version="1.0" encoding="utf-8"?>\n'
            '<resources>\n'
            '    <color name="vendor_notification_color">#2563EB</color>\n'
            '</resources>\n')

# 4) manifest meta-data (FCM default colour)
s = open(manifest, encoding='utf-8').read()
META = ('<meta-data android:name="com.google.firebase.messaging.default_notification_color" '
        'android:resource="@color/vendor_notification_color"/>')
if 'default_notification_color' not in s:
    if '</application>' not in s:
        sys.exit('</application> not found in AndroidManifest.xml')
    s = s.replace('</application>', '        ' + META + '\n    </application>', 1)
    open(manifest, 'w', encoding='utf-8').write(s)

print('notification sound + colour applied (res/raw/new_order.wav)')
