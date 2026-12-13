"""Rider app: "Naye orders" notification ki alag awaaz, flutter create ke baad.

Usage: python3 tool/patch_notification.py android   (deploy.yml khud chalata hai agar yeh file maujood ho)

Kya karta hai:
  1. tool/res/new_order.wav ko android/app/src/main/res/raw/new_order.wav mein copy karta hai
     (push.dart 'new_orders_v2' channel isi awaaz se banata hai: RawResourceAndroidNotificationSound).
  2. res/raw/keep.xml: release build (resource shrinker) is awaaz ko 'unused' samajh kar hata na de.

Kuch na mile to build ko chupchap kharab karne ke bajaye saaf error deta hai.
"""
import os
import shutil
import sys

android_dir = sys.argv[1] if len(sys.argv) > 1 else 'android'
here = os.path.dirname(os.path.abspath(__file__))
src_wav = os.path.join(here, 'res', 'new_order.wav')
raw = os.path.join(android_dir, 'app', 'src', 'main', 'res', 'raw')

if not os.path.exists(src_wav):
    sys.exit('tool/res/new_order.wav nahi mili')
if not os.path.isdir(os.path.join(android_dir, 'app', 'src', 'main')):
    sys.exit('android/app/src/main nahi mila: ' + android_dir)

os.makedirs(raw, exist_ok=True)
shutil.copyfile(src_wav, os.path.join(raw, 'new_order.wav'))
with open(os.path.join(raw, 'keep.xml'), 'w', encoding='utf-8') as f:
    f.write('<?xml version="1.0" encoding="utf-8"?>\n'
            '<resources xmlns:tools="http://schemas.android.com/tools" tools:keep="@raw/new_order" />\n')
print('notification sound laga di (res/raw/new_order.wav)')
