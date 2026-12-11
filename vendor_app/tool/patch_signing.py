"""Adds release signing after `flutter create` (signed AAB / APK for the Play Store).

Usage: python3 tool/patch_signing.py android/app

- Adds a 'release' signingConfig that reads `android/key.properties` to `build.gradle.kts` (or the older `build.gradle`)
  and makes the release buildType sign with it (it used to sign with the debug key).
- key.properties / the keystore are not this script's job: the workflow creates them from GitHub Secrets. They never go into the repo / zip.
- Running it again changes nothing (idempotent). If a pattern is not found it fails with a clear error (it never signs wrongly in silence).
"""
import os
import re
import sys

app_dir = sys.argv[1]
MARK = 'vendor-release-signing'

KTS_IMPORTS = f'''// {MARK}
import java.io.FileInputStream
import java.util.Properties

'''
KTS_HEAD = '''val keystoreProperties = Properties()
val keystorePropertiesFile = rootProject.file("key.properties")
if (keystorePropertiesFile.exists()) {
    keystoreProperties.load(FileInputStream(keystorePropertiesFile))
}

'''
KTS_CFG = '''    signingConfigs {
        create("release") {
            keyAlias = keystoreProperties["keyAlias"] as String?
            keyPassword = keystoreProperties["keyPassword"] as String?
            storeFile = keystoreProperties["storeFile"]?.let { file(it as String) }
            storePassword = keystoreProperties["storePassword"] as String?
        }
    }

'''
GROOVY_HEAD = f'''// {MARK}
def keystoreProperties = new Properties()
def keystorePropertiesFile = rootProject.file('key.properties')
if (keystorePropertiesFile.exists()) {{
    keystoreProperties.load(new FileInputStream(keystorePropertiesFile))
}}

'''
GROOVY_CFG = '''    signingConfigs {
        release {
            keyAlias keystoreProperties['keyAlias']
            keyPassword keystoreProperties['keyPassword']
            storeFile keystoreProperties['storeFile'] ? file(keystoreProperties['storeFile']) : null
            storePassword keystoreProperties['storePassword']
        }
    }

'''

for name in ('build.gradle.kts', 'build.gradle'):
    p = os.path.join(app_dir, name)
    if not os.path.exists(p):
        continue
    s = open(p, encoding='utf-8').read()
    if MARK in s:
        print(f'{name}: signing already applied')
        sys.exit(0)
    kts = name.endswith('.kts')
    # 1) signingConfigs inside android { }, before buildTypes
    m = re.search(r'^([ \t]*)buildTypes\s*\{', s, re.M)
    if not m:
        sys.exit(f'{name}: buildTypes not found - could not apply signing')
    s = s[:m.start()] + (KTS_CFG if kts else GROOVY_CFG) + s[m.start():]
    # 2) sign release with the release key instead of debug
    if kts:
        s, n = re.subn(r'signingConfig\s*=\s*signingConfigs\.getByName\("debug"\)',
                       'signingConfig = signingConfigs.getByName("release")', s, count=1)
    else:
        s, n = re.subn(r'signingConfig\s+signingConfigs\.debug', 'signingConfig signingConfigs.release', s, count=1)
    if not n:
        sys.exit(f'{name}: release signingConfig (debug) not found - check the gradle file')
    # plugins { } must stay first: imports at the very top, properties right before android { }
    a = re.search(r'^android\s*\{', s, re.M)
    if not a:
        sys.exit(f'{name}: android {{ block not found - could not apply signing')
    s = s[:a.start()] + (KTS_HEAD if kts else GROOVY_HEAD) + s[a.start():]
    if kts:
        s = KTS_IMPORTS + s
    open(p, 'w', encoding='utf-8').write(s)
    print(f'{name}: release signing applied')
    break
else:
    sys.exit('build.gradle(.kts) not found')
