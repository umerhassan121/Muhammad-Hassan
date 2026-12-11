"""Adds the required permissions + app name to AndroidManifest.xml after flutter create (Customer app).
Usage: python3 tool/patch_manifest.py android/app/src/main/AndroidManifest.xml "App Name"
(The app name comes from the workflow's APP_NAME - it changes from one place only.)
"""
import re
import sys
from xml.sax.saxutils import quoteattr

path = sys.argv[1]
app_name = sys.argv[2] if len(sys.argv) > 2 else 'Customer App'
s = open(path, encoding='utf-8').read()

# The customer app does not need background location: only foreground GPS (on button press) to choose an area.
PERMS = [
    'android.permission.INTERNET',
    'android.permission.POST_NOTIFICATIONS',     # order status alerts (Android 13+), Phase C11
    'android.permission.VIBRATE',
    'android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS',   # help for "Battery: Unrestricted" (Phase C11)
    'android.permission.ACCESS_COARSE_LOCATION',
    'android.permission.ACCESS_FINE_LOCATION',
]
add = ''.join(f'    <uses-permission android:name="{p}"/>\n' for p in PERMS if p not in s)

# Android 11+ package visibility: opening links (https) and calls (tel)
INTENTS = '''        <intent><action android:name="android.intent.action.VIEW"/><data android:scheme="https"/></intent>
        <intent><action android:name="android.intent.action.DIAL"/><data android:scheme="tel"/></intent>
'''
if '<queries>' in s:
    if 'android.intent.action.DIAL' not in s:
        s = s.replace('<queries>', '<queries>\n' + INTENTS, 1)
else:
    add += '    <queries>\n' + INTENTS + '    </queries>\n'

if add:
    if '<application' not in s:
        sys.exit('<application not found in AndroidManifest.xml')
    s = s.replace('<application', add + '    <application', 1)

# Push notification: FCM default channel (the server sends to 'order_updates' / 'offers' in customer_push.py)
META = '<meta-data android:name="com.google.firebase.messaging.default_notification_channel_id" android:value="order_updates"/>'
if 'default_notification_channel_id' not in s:
    if '</application>' not in s:
        sys.exit('</application> not found in AndroidManifest.xml')
    s = s.replace('</application>', '        ' + META + '\n    </application>', 1)

# app name (shown under the icon on the phone)
if not re.search(r'android:label="[^"]*"', s):
    sys.exit('android:label not found in AndroidManifest.xml')
s = re.sub(r'android:label="[^"]*"', 'android:label=' + quoteattr(app_name), s, count=1)

open(path, 'w', encoding='utf-8').write(s)
print('manifest patched')
