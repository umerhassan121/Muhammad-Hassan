"""Salesman Step 4: messages aur templates translation system mein hain ya nahi (Django nahi chahiye).

Run from the project root:  python -I tests/test_salesman_i18n_pure.py

Jaanch:
  1. Salesman ki Python files mein koi Roman Urdu message nahi (sirf English).
  2. templates/salesman/*.html ka har {% t "..." %} text catalog mein hai, aur {} ki ginti values ke barabar hai.
  3. Catalog ke English aur Urdu mein {} barabar, Urdu mein single quote nahi.
  4. Asal translate() se: pure message, naam / raqam wale message, aur English par koi tabdeeli nahi.
"""
import ast
import glob
import importlib
import os
import re
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# app package ko Django ke baghair load karna: sirf i18n modules chahiye
_app = types.ModuleType('app'); _app.__path__ = [os.path.join(ROOT, 'app')]; sys.modules['app'] = _app
_i18n = types.ModuleType('app.i18n'); _i18n.__path__ = [os.path.join(ROOT, 'app/i18n')]; sys.modules['app.i18n'] = _i18n
_dj = types.ModuleType('django'); _dj_core = types.ModuleType('django.core'); _dj_cache = types.ModuleType('django.core.cache')


class _Cache:
    def get_or_set(self, key, load, timeout=None):
        return load()


_dj_cache.cache = _Cache()
for _n, _m in (('django', _dj), ('django.core', _dj_core), ('django.core.cache', _dj_cache)):
    sys.modules.setdefault(_n, _m)

pm = importlib.import_module('app.i18n.portal_messages')
st = importlib.import_module('app.i18n.server_t')
step4 = importlib.import_module('app.i18n.salesman_step4')

PY_FILES = [
    'app/utils/salesman_orders.py', 'app/utils/order_approval.py', 'app/utils/credit.py',
    'app/utils/salesman_collections.py', 'app/utils/wholesale_cart.py', 'app/customer/views_salesman.py',
    'app/security/salesman_access.py', 'app/views_frontend/pos_sales/salesman_collections.py',
]
ROMAN = re.compile(
    r'\b(nahi|karein|karen|likhein|chunein|dobara|manzoor|manzoori|wasooli|dukan|dukanen|raqam|khata|wajah|'
    r'tareeqa|zyada|kam hai|ho gaya|ho gayi|hai|jodein|koshish|ijazat|rabta|bheja|mila|baqi|khud)\b', re.I)
T_TAG = re.compile(r'\{%\s*t\s+"((?:[^"\\]|\\.)*)"([^%]*)%\}')
PH = re.compile(r'\{[^{}]*\}')


def _py_strings(path):
    with open(os.path.join(ROOT, path), encoding='utf-8') as fh:
        tree = ast.parse(fh.read())
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            body = getattr(node, 'body', [])
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], 'value', None), ast.Constant):
                docstrings.add(id(body[0].value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            yield node.value


class PythonMessagesAreEnglish(unittest.TestCase):
    def test_no_roman_urdu_in_string_literals(self):
        bad = []
        for path in PY_FILES:
            for text in _py_strings(path):
                if ROMAN.search(text):
                    bad.append('%s: %s' % (path, text[:80]))
        self.assertEqual(bad, [], 'Roman Urdu messages baqi hain')


class CatalogRules(unittest.TestCase):
    def test_placeholder_parity_and_no_single_quote(self):
        for en, ur in list(step4.SALESMAN_CATALOG) + list(step4.SALESMAN_TAG):
            self.assertEqual(len(PH.findall(en)), len(PH.findall(ur)), en)
            self.assertNotIn("'", ur, en)

    def test_template_tags_exist_in_catalog(self):
        known = {st._split(en)[1].lower() for en, _ in list(pm.CATALOG) + list(pm.TAG_ONLY)}
        missing = []
        for path in sorted(glob.glob(os.path.join(ROOT, 'templates/salesman/*.html'))):
            with open(path, encoding='utf-8') as fh:
                src = fh.read()
            for text, rest in T_TAG.findall(src):
                if st._split(text)[1].lower() not in known:
                    missing.append('%s: %s' % (os.path.basename(path), text))
                # values: {} ki ginti = tag ke baad ke arguments (filter ke andar space nahi hota)
                args = [a for a in re.split(r'\s+', rest.strip()) if a]
                self.assertEqual(len(PH.findall(text)), len(args), '%s: %s' % (os.path.basename(path), text))
        self.assertEqual(missing, [], 'catalog mein nahi')

    def test_templates_load_the_tag_library(self):
        for path in sorted(glob.glob(os.path.join(ROOT, 'templates/salesman/*.html'))):
            with open(path, encoding='utf-8') as fh:
                src = fh.read()
            if T_TAG.search(src) or '{% t ' in src:
                self.assertIn('portal_i18n', src, os.path.basename(path))


class RealTranslate(unittest.TestCase):
    def test_fixed_messages(self):
        self.assertEqual(st.translate('This shop is not on your route.', 'ur'), 'یہ دکان آپ کے روٹ میں نہیں ہے۔')
        self.assertEqual(st.translate('You cannot approve or reject your own order.', 'ur'),
                         'آپ اپنا آرڈر خود منظور یا مسترد نہیں کر سکتے۔')

    def test_messages_with_values(self):
        self.assertEqual(st.translate('Stock is short: DAP (need 10, available 3)', 'ur'),
                         'اسٹاک کم ہے: DAP (چاہیے 10، موجود 3)')
        self.assertEqual(st.translate('Collection of Rs 5,000 recorded. The admin will verify it.', 'ur'),
                         'Rs 5,000 کی وصولی درج ہو گئی۔ ایڈمن تصدیق کرے گا۔')
        self.assertEqual(st.translate('Product #7: This product is no longer available.', 'ur'),
                         'پروڈکٹ #7: یہ پروڈکٹ اب دستیاب نہیں۔')
        self.assertEqual(st.translate('The amount is more than the shop outstanding (Rs 1,200.00).', 'ur'),
                         'رقم دکان کے بقایا (Rs 1,200.00) سے زیادہ ہے۔')

    def test_credit_message(self):
        en = ('Credit limit exceeded: limit Rs 50,000.00, used so far Rs 40,000.00, '
              'this order amount Rs 15,000.00. Rs 5,000.00 over the limit.')
        ur = st.translate(en, 'ur')
        self.assertIn('5,000.00', ur)
        self.assertNotIn('exceeded', ur)

    def test_reordered_placeholders(self):
        ur = st.translate('Ali: Rs 500 from Khan Store (Cash). Waiting for verification.', 'ur')
        self.assertTrue(ur.startswith('Ali: Khan Store سے Rs 500 (Cash)'), ur)

    def test_emoji_prefix_kept(self):
        self.assertTrue(st.translate('✅ Order #12 approved.', 'ur').startswith('✅ '))

    def test_english_untouched(self):
        self.assertEqual(st.translate('This shop is not on your route.', 'en'), 'This shop is not on your route.')

    def test_tag_text_for_choices(self):
        for label in ('Cash', 'Cheque', 'Bank', 'Pending verification', 'Verified', 'Rejected', 'Pending', 'Confirmed'):
            self.assertNotEqual(st.translate_template(label, 'ur'), label, label)


if __name__ == '__main__':
    unittest.main()
