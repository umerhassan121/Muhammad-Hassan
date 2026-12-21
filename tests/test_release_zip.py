import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    'make_release_zip', Path(__file__).resolve().parent.parent / 'tools' / 'make_release_zip.py')
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)
FAKE = 'ab' * 32


class ReleaseZipTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'project'
        self.out = Path(tmp.name) / 'out.zip'
        for name, text in {'license_private.key': FAKE, 'license.key': 'x', '.env': 'x', 'db.sqlite3': 'x',
                           '.env.example': '# A=', 'app/code.py': 'print(1)', 'logs/debug.log': 'x'}.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def test_secrets_and_data_are_left_out(self):
        tool.build(self.root, self.out)
        with zipfile.ZipFile(self.out) as zf:
            self.assertEqual(sorted(zf.namelist()), ['.env.example', 'app/code.py'])

    def test_copied_key_inside_another_file_stops_the_zip(self):
        (self.root / 'app/oops.py').write_text(f"KEY = '{FAKE.upper()}'")
        with self.assertRaises(SystemExit):
            tool.build(self.root, self.out)
        self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()
