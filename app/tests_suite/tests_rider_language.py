"""Step 6: rider pages English mein hain aur Urdu rider_step6.py / dictionary se aati hai.
Jo templates "done" list mein hain unka har English text tarjuma hona zaroori hai (scripts/rider_i18n_audit.py)."""
import importlib.util
from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
RIDER_DIR = ROOT / 'templates' / 'customer_portal' / 'rider'

# Jo parts mukammal ho chuke (har part ke baad yahan templates jodte jayen)
DONE = [
    'home.html', '_order_card.html', '_rider_menu.html', '_act_pickup.html', '_act_deliver.html', 'base.html',
    'history.html', 'earnings.html', '_payout.html', '_goals.html',
    'shifts.html', 'hotspots.html', 'documents.html', 'settings.html', '_battery_saver.html', '_live_location.html',
    'disputes.html', 'dispute_detail.html', 'review.html', 'support.html', '_support_chat.html',
    'login.html', 'register.html', 'forgot_password.html', 'reset_password.html',
]


def _audit():
    spec = importlib.util.spec_from_file_location('rider_i18n_audit', ROOT / 'scripts' / 'rider_i18n_audit.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class RiderCatalog(SimpleTestCase):
    def test_placeholders_match(self):
        from app.i18n import rider_step6 as r
        for name in ('RIDER_TAG', 'RIDER_CATALOG'):
            for en, ur in getattr(r, name):
                self.assertEqual(en.count('{}'), ur.count('{}'), '{} count alag hai: %s' % en)

    def test_no_single_quote_in_urdu(self):
        from app.i18n import rider_step6 as r
        for name in ('RIDER_DEFAULTS', 'RIDER_TAG', 'RIDER_CATALOG'):
            for en, ur in getattr(r, name):
                import re
                self.assertNotIn("'", re.sub(r'<[^>]*>', '', ur), 'Urdu text mein single quote nahi: %s' % en)

    def test_no_duplicate_keys(self):
        from app.i18n import rider_step6 as r
        for name in ('RIDER_DEFAULTS', 'RIDER_TAG'):
            keys = [en.lower() for en, _ in getattr(r, name)]
            self.assertEqual(len(keys), len(set(keys)), name + ' mein dohra key')


class RiderTemplatesTranslated(SimpleTestCase):
    def test_done_templates_fully_translated(self):
        a = _audit()
        keys = a.known_keys()
        bad = []
        for name in DONE:
            src = (RIDER_DIR / name).read_text(encoding='utf-8')
            bad += ['%s: {%% t %%} %s' % (name, t) for t in a.tag_texts(src) if a.core(t) not in keys]
            for n in a.text_nodes(src):
                c = a.core(n)
                import re
                if re.search(r'[A-Za-z]{2}', c) and not re.fullmatch(r'[x0-9 +\-]+', c) and c not in keys:
                    bad.append('%s: %s' % (name, n))
        self.assertEqual(bad, [], 'Urdu tarjuma nahi mila:\n' + '\n'.join(bad))

    def test_tag_renders_urdu_with_values(self):
        from django.template import Context, Template
        out = Template('{% load portal_i18n %}{% t "Batch route — {} orders together" n %}').render(
            Context({'LANG_CODE': 'ur', 'n': 3}))
        self.assertIn('3', out)
        self.assertIn('بیچ روٹ', out)
        en = Template('{% load portal_i18n %}{% t "Batch route — {} orders together" n %}').render(
            Context({'LANG_CODE': 'en', 'n': 3}))
        self.assertEqual(en, 'Batch route — 3 orders together')


class RiderViewMessages(SimpleTestCase):
    def test_rider_view_messages_have_urdu(self):
        """views_rider_portal / nav / payouts / sos ke seedhe messages (admin wale nahi) catalog mein hon."""
        from app.i18n.server_t import translate
        for text in (
            'ℹ️ You have no active orders to navigate.',
            '✅ Request for Rs. 500 sent. You will be notified when it is paid.',
            '↩️ Order #12 given back. It goes to other riders now.',
            'SOS is currently unavailable. Call 999 if you are in danger.',
            '🔒 Too many attempts. Please try again later.',
        ):
            self.assertNotEqual(translate(text, 'ur'), text, 'Urdu nahi mila: ' + text)
