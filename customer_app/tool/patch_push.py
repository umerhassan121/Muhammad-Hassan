"""Android gradle patch for push notifications after flutter create.

Usage: python3 tool/patch_push.py android store.uqn88.customer

What it does:
  1. ALWAYS: turns on "core library desugaring" (needed by flutter_local_notifications).
  2. If android/app/google-services.json exists:
       - checks that its package name matches APP_ID
       - applies the Google Services gradle plugin (for Firebase config)
     If it does not exist, only a warning - the APK is still built, push just stays off.

If anything is in an unexpected format it fails with a clear error instead of silently breaking the build.
"""
import json
import os
import re
import sys

android_dir = sys.argv[1]
app_id = sys.argv[2] if len(sys.argv) > 2 else ''
app_dir = os.path.join(android_dir, 'app')

DESUGAR_VER = '2.1.4'
GMS_VER = '4.4.2'


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def find(folder, *names):
    for n in names:
        p = os.path.join(folder, n)
        if os.path.exists(p):
            return p
    return None


# ------------------------------------------------------------ app/build.gradle(.kts)
app_gradle = find(app_dir, 'build.gradle.kts', 'build.gradle')
if not app_gradle:
    sys.exit('android/app/build.gradle(.kts) not found')
kts = app_gradle.endswith('.kts')
s = read(app_gradle)

# 1) desugaring flag
if 'oreLibraryDesugaringEnabled' not in s:
    flag = 'isCoreLibraryDesugaringEnabled = true' if kts else 'coreLibraryDesugaringEnabled true'
    if re.search(r'compileOptions\s*\{', s):
        s = re.sub(r'(compileOptions\s*\{)', r'\1\n        ' + flag, s, count=1)
    elif re.search(r'android\s*\{', s):
        s = re.sub(r'(android\s*\{)', r'\1\n    compileOptions {\n        ' + flag + '\n    }', s, count=1)
    else:
        sys.exit('android { } block not found (desugaring)')

# 2) desugar library dependency
if 'coreLibraryDesugaring(' not in s and "coreLibraryDesugaring '" not in s:
    dep = (f'coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:{DESUGAR_VER}")' if kts
           else f"coreLibraryDesugaring 'com.android.tools:desugar_jdk_libs:{DESUGAR_VER}'")
    s += f'\ndependencies {{\n    {dep}\n}}\n'
print(f'desugaring on ({os.path.basename(app_gradle)})')

# ------------------------------------------------------------ Firebase (google-services)
gs_json = os.path.join(app_dir, 'google-services.json')
if not os.path.exists(gs_json):
    write(app_gradle, s)
    print('WARNING: google-services.json missing - push notifications will be off in this APK.')
    sys.exit(0)

try:
    gs = json.loads(read(gs_json))
except ValueError:
    sys.exit('google-services.json is not valid JSON (paste the GOOGLE_SERVICES_JSON secret again)')
pkgs = [c.get('client_info', {}).get('android_client_info', {}).get('package_name')
        for c in gs.get('client', [])]
if app_id and app_id not in pkgs:
    sys.exit(f'google-services.json does not contain package "{app_id}" (found: {pkgs}). '
             f'Create the Android app in Firebase with this package name.')

# plugin version in the plugins { } of settings.gradle(.kts)
settings = find(android_dir, 'settings.gradle.kts', 'settings.gradle')
if not settings:
    sys.exit('android/settings.gradle(.kts) not found')
st = read(settings)
if 'com.google.gms.google-services' not in st:
    m = re.search(r'^([ \t]*)id\s*\(?\s*"com\.android\.application"\s*\)?[^\n]*apply false[^\n]*$', st, re.M)
    if not m:
        sys.exit('com.android.application plugin line not found in settings.gradle - '
                 'the google-services plugin has to be applied manually')
    ind = m.group(1)
    line = (f'{ind}id("com.google.gms.google-services") version "{GMS_VER}" apply false' if settings.endswith('.kts')
            else f'{ind}id "com.google.gms.google-services" version "{GMS_VER}" apply false')
    st = st[:m.end()] + '\n' + line + st[m.end():]
    write(settings, st)

# plugin in the plugins { } of app/build.gradle
if 'com.google.gms.google-services' not in s:
    m = re.search(r'^([ \t]*)id\s*\(?\s*"com\.android\.application"\s*\)?[^\n]*$', s, re.M)
    if not m:
        sys.exit('com.android.application plugin line not found in app/build.gradle')
    ind = m.group(1)
    line = f'{ind}id("com.google.gms.google-services")' if kts else f'{ind}id "com.google.gms.google-services"'
    s = s[:m.end()] + '\n' + line + s[m.end():]
write(app_gradle, s)
print(f'google-services plugin applied (package {app_id})')
