"""Share karne wali ZIP banata hai, secrets aur private data ke baghair.

    python tools/make_release_zip.py ../project.zip

Agar kisi file mein private key mil jaye to ZIP nahi banti.
"""
import fnmatch
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {'.git', '__pycache__', '_backups', 'media', 'dbbackup', 'django_cache',
             'venv', '.venv', 'node_modules', 'build', '.dart_tool'}
SKIP_FILES = ('*.key', '*.pem', '*.jks', '*.keystore', 'key.properties', 'google-services.json',
              '.env', '.env.*', '.install_id', '*.sqlite3*', '*.db', '*.bak*', '*.bad',
              '*.log', '*.log.*', '*.pyc', '*.zip')
ALWAYS_KEEP = {'.env.example'}
SECRET_FILE = 'license_private.key'
PEM_MARK = b'PRIVATE ' + b'KEY-----'


def is_skipped(name):
    return name not in ALWAYS_KEEP and any(fnmatch.fnmatch(name.lower(), p) for p in SKIP_FILES)


def release_files(root):
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            path = Path(folder) / name
            if not is_skipped(name) and not path.is_symlink():
                yield path


def secrets_of(root):
    marks = [PEM_MARK]
    key_file = root / SECRET_FILE
    if key_file.is_file():
        value = key_file.read_bytes().strip()
        if value:
            marks += [value.lower(), value.upper()]
    return marks


def build(root, target):
    root, target = Path(root).resolve(), Path(target).resolve()
    files = [p for p in release_files(root) if p != target]
    marks = secrets_of(root)
    bad = [p for p in files if any(m in p.read_bytes() for m in marks)]
    if bad:
        raise SystemExit('ZIP nahi bani. Private key in files mein hai:\n  '
                         + '\n  '.join(str(p.relative_to(root)) for p in bad))
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, path.relative_to(root).as_posix())
    return len(files)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Istemaal: python tools/make_release_zip.py <output.zip>')
    print(f'{build(ROOT, sys.argv[1])} files ZIP mein: {sys.argv[1]}')
