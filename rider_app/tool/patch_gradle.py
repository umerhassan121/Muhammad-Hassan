"""flutter create ke baad Android applicationId (package name) set karta hai.
Usage: python3 tool/patch_gradle.py android/app com.khanewal.riders88.app
(Sirf applicationId badalta hai - namespace / MainActivity ko nahi chhedta, is liye build safe rehta hai.)
"""
import os
import re
import sys

app_dir, app_id = sys.argv[1], sys.argv[2]

# Maven Central 429 (Too Many Requests) se bachne ke liye Google ka mirror pehle try karo.
GRADLE_MIRROR = """beforeSettings { s ->
    def m = 'https://maven-central.storage-download.googleapis.com/maven2/'
    s.pluginManagement.repositories {
        maven { url = m }
        google()
        gradlePluginPortal()
    }
    s.dependencyResolutionManagement.repositories {
        maven { url = m }
        google()
    }
}
"""
gradle_home = os.environ.get('GRADLE_USER_HOME') or os.path.join(os.path.expanduser('~'), '.gradle')
init_dir = os.path.join(gradle_home, 'init.d')
os.makedirs(init_dir, exist_ok=True)
with open(os.path.join(init_dir, 'mirror.gradle'), 'w', encoding='utf-8') as f:
    f.write(GRADLE_MIRROR)
print('Gradle mirror set')

done = False
for name in ('build.gradle.kts', 'build.gradle'):
    p = os.path.join(app_dir, name)
    if not os.path.exists(p):
        continue
    s = open(p, encoding='utf-8').read()
    new, n = re.subn(r'applicationId\s*=?\s*"[^"]*"', f'applicationId = "{app_id}"', s, count=1)
    if n:
        open(p, 'w', encoding='utf-8').write(new)
        print(f'applicationId = {app_id}  ({name})')
        done = True
        break
if not done:
    sys.exit('applicationId nahi mila - build.gradle dekhein')
