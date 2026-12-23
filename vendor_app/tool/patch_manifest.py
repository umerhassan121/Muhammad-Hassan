"""Adds the required permissions + app name to AndroidManifest.xml after `flutter create`.
Usage: python3 tool/patch_manifest.py android/app/src/main/AndroidManifest.xml "App Name"
(The app name comes from the workflow's APP_NAME - it is changed in one place only.)
"""
import re
import sys
from xml.sax.saxutils import quoteattr

path = sys.argv[1]
app_name = sys.argv[2] if len(sys.argv) > 2 else 'Vendor App'
s = open(path, encoding='utf-8').read()

# The vendor app does not need background location (that is the rider app's job). Phase V15: to verify the store location,
# only foreground GPS (once, when the button is tapped) - ACCESS_FINE / COARSE.
PERMS = [
    'android.permission.INTERNET',
    # Purchases: barcode scan (mobile_scanner)
    'android.permission.CAMERA',
    'android.permission.POST_NOTIFICATIONS',
    'android.permission.WAKE_LOCK',
    'android.permission.VIBRATE',
    'android.permission.ACCESS_COARSE_LOCATION',
    'android.permission.ACCESS_FINE_LOCATION',
    # Phase V7: permission for 'Battery: Unrestricted' (permissions_help screen) - so new-order alerts are not suppressed
    'android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS',
]
add = ''.join(f'    <uses-permission android:name="{p}"/>\n' for p in PERMS if p not in s)

INTENTS = '''        <intent><action android:name="android.intent.action.VIEW"/><data android:scheme="https"/></intent>
        <intent><action android:name="android.intent.action.DIAL"/><data android:scheme="tel"/></intent>
'''
if '<queries>' in s:
    if 'android.intent.action.DIAL' not in s:
        s = s.replace('<queries>', '<queries>\n' + INTENTS, 1)
else:
    add += '    <queries>\n' + INTENTS + '    </queries>\n'

# Phase V9-B: camera app (to take photos) - package visibility on Android 11+
CAMERA_INTENT = '        <intent><action android:name="android.media.action.IMAGE_CAPTURE"/></intent>\n'
if '<queries>' in s:
    if 'android.media.action.IMAGE_CAPTURE' not in s:
        s = s.replace('<queries>', '<queries>\n' + CAMERA_INTENT, 1)
elif 'android.media.action.IMAGE_CAPTURE' not in add:
    add = add.replace('    </queries>\n', CAMERA_INTENT + '    </queries>\n', 1)

if add:
    s = s.replace('<application', add + '    <application', 1)

# Phase V9-B: image_cropper's crop screen (UCrop) - without it the app crashes on crop.
# CAMERA is declared for barcode scanning; image_picker then asks for it before opening the system camera.
UCROP = ('        <activity android:name="com.yalantis.ucrop.UCropActivity" android:screenOrientation="portrait" '
         'android:theme="@style/Theme.AppCompat.Light.NoActionBar"/>')
if 'com.yalantis.ucrop.UCropActivity' not in s:
    s = s.replace('</application>', UCROP + '\n    </application>', 1)

# Push notifications: default FCM channel (the server's vendor_push.py sends to the 'new_orders' / 'updates' channels)
META = '<meta-data android:name="com.google.firebase.messaging.default_notification_channel_id" android:value="new_orders"/>'
if 'default_notification_channel_id' not in s:
    s = s.replace('</application>', '        ' + META + '\n    </application>', 1)

# app name (shown under the icon on the phone)
s = re.sub(r'android:label="[^"]*"', 'android:label=' + quoteattr(app_name), s, count=1)

open(path, 'w', encoding='utf-8').write(s)
print('manifest patched')
