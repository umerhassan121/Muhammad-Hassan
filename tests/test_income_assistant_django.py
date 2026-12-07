"""Django test - income assistant (awaaz / chat): view + tools. Gemini ko mock kiya hai, network nahi chalta.

Copy to app/tests_income_assistant.py aur chalao:  python manage.py test app.tests_income_assistant
NOTE: Django install ke baghair likha gaya - field naam alag hon to setUp theek karo (assertions asal cheez hain).
"""
import json
from datetime import date
from decimal import Decimal as D
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from app.models import IncomeEntry, IncomeSource
from app.utils import income_assistant as ia


def text_resp(t):
    return {'candidates': [{'content': {'role': 'model', 'parts': [{'text': t}]}}]}


def call_resp(name, args):
    return {'candidates': [{'content': {'role': 'model', 'parts': [{'functionCall': {'name': name, 'args': args}}]}}]}


class AssistantViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('boss', 'b@x.com', 'pw')
        self.client.force_login(self.user)
        self.url = reverse('income_assistant_ask')
        self.root = IncomeSource.objects.create(name='Service')
        self.lab = IncomeSource.objects.create(name='Labour', parent=self.root)
        self.idle = IncomeSource.objects.create(name='Delivery')
        IncomeEntry.objects.create(source=self.lab, entry_date=date.today(), income=D('1000'), expense=D('800'))

    def post(self, payload, **extra):
        return self.client.post(self.url, json.dumps(payload), content_type='application/json', **extra)

    def test_get_not_allowed_and_anonymous_redirected(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.post({'question': 'x'}).status_code, 302)

    def test_no_key_gives_friendly_error(self):
        with mock.patch.dict('os.environ', {'GEMINI_API_KEY': ''}):
            r = self.post({'question': 'nafa?'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('GEMINI_API_KEY', r.json()['error'])

    def test_bad_json_and_empty_question(self):
        self.assertEqual(self.client.post(self.url, 'not json', content_type='application/json').status_code, 400)
        r = self.post({'question': '  '})
        self.assertIn('error', r.json())

    def test_tool_numbers_reach_the_model_and_answer_comes_back(self):
        seen = []

        def fake(key, model, system, contents, tools):
            seen.append(contents)
            if len(seen) == 1:
                return call_resp('sources_summary', {'period': 'today'})
            return text_resp('Service ka nafa 200 hai')

        with mock.patch.dict('os.environ', {'GEMINI_API_KEY': 'k'}), mock.patch.object(ia, 'ask_gemini', fake):
            r = self.post({'question': 'Service ka nafa?', 'voice': False})
        self.assertEqual(r.json(), {'answer': 'Service ka nafa 200 hai'})
        result = seen[1][-1]['parts'][0]['functionResponse']['response']['result']
        rows = {s['name']: s for s in result['sources']}
        self.assertEqual(rows['Labour']['own_profit'], 200.0)
        self.assertEqual(rows['Service']['total_profit'], 200.0)       # parent includes the child
        self.assertEqual(rows['Service']['own_income'], 0.0)

    def test_pending_entries_skips_folder_and_done_sources(self):
        from app.views_frontend.finance import income_sources as v
        out = v._assistant_tool_pending_entries({}, date.today())
        names = [p['name'] for p in out['pending']]
        self.assertEqual(names, ['Delivery'])        # Labour done today, Service is only a folder

    def test_daily_profit_and_source_lookup(self):
        from app.views_frontend.finance import income_sources as v
        out = v._assistant_tool_daily_profit({'source_name': 'service', 'period': 'today'}, date.today())
        self.assertEqual(out['days'][0]['profit'], 200.0)
        with self.assertRaises(ValueError):
            v._assistant_tool_daily_profit({'source_name': 'nahi hai'}, date.today())
        with self.assertRaises(ValueError):
            v._assistant_tool_daily_profit({'source_name': 'Service', 'period': 'custom',
                                            'start_date': '2026-01-01', 'end_date': '2026-12-31'}, date.today())

    def test_unknown_tool_is_refused(self):
        from app.views_frontend.finance import income_sources as v
        with self.assertRaises(ValueError):
            v._assistant_run_tool('delete_everything', {}, date.today())
