"""Applies the notification colour after flutter create (Customer app, orange).

Usage: python3 tool/patch_notification.py android

What it does:
  1. res/values/customer_notification.xml: the orange notification colour.
  2. The default FCM notification colour in AndroidManifest.xml.
The customer app's alert sound is Android's default (no separate .wav - the vendor app's "new order" sound is only for vendors).

If anything is missing it fails with a clear error instead of silently breaking the build.
"""
import os
import sys

android_dir = sys.argv[1] if len(sys.argv) > 1 else 'android'
res = os.path.join(android_dir, 'app', 'src', 'main', 'res')
manifest = os.path.join(android_dir, 'app', 'src', 'main', 'AndroidManifest.xml')

if not os.path.exists(manifest):
    sys.exit('AndroidManifest.xml not found: ' + manifest)

values = os.path.join(res, 'values')
os.makedirs(values, exist_ok=True)
with open(os.path.join(values, 'customer_notification.xml'), 'w', encoding='utf-8') as f:
    f.write('<?xml version="1.0" encoding="utf-8"?>\n'
            '<resources>\n'
            '    <color name="customer_notification_color">#E8590C</color>\n'
            '</resources>\n')

s = open(manifest, encoding='utf-8').read()
META = ('<meta-data android:name="com.google.firebase.messaging.default_notification_color" '
        'android:resource="@color/customer_notification_color"/>')
if 'default_notification_color' not in s:
    if '</application>' not in s:
        sys.exit('</application> not found in AndroidManifest.xml')
    s = s.replace('</application>', '        ' + META + '\n    </application>', 1)
    open(manifest, 'w', encoding='utf-8').write(s)

print('notification colour applied')
