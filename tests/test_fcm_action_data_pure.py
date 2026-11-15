"""APK ke Accept/Decline buttons: data-only FCM message (pure Python; firebase/Django ki zaroorat nahi)."""
import json
import pathlib

_SRC = (pathlib.Path(__file__).resolve().parents[1] / 'app' / 'utils' / 'push_service.py').read_text()
_FN = _SRC[_SRC.index('def fcm_action_data'):_SRC.index('def fcm_message_parts')]
_NS = {}
exec(_FN, _NS)
fcm_action_data = _NS['fcm_action_data']

_PROF = {'kind': 'rider', 'urgent': True, 'tag': 'rider-order-5', 'actions': [
    {'action': 'accept', 'title': 'Accept', 'token': 'tok-a'},
    {'action': 'decline', 'title': 'Decline', 'token': 'tok-d'},
    {'action': 'extra', 'title': 'Third', 'token': 'tok-x'},
]}


def test_action_data_is_all_strings_and_has_two_buttons():
    d = fcm_action_data('New order #5', 'Pick up from Store', '/shop/rider/', _PROF)
    assert d['act'] == '1' and d['kind'] == 'rider' and d['tag'] == 'rider-order-5'
    assert all(isinstance(v, str) for v in d.values())        # FCM data: sirf string
    acts = json.loads(d['actions'])
    assert [a['action'] for a in acts] == ['accept', 'decline']
    assert acts[0]['token'] == 'tok-a' and acts[1]['title'] == 'Decline'


def test_buttons_without_token_are_dropped_and_text_trimmed():
    prof = dict(_PROF, actions=[{'action': 'open', 'title': 'Open', 'url': '/shop/rider/'}])
    d = fcm_action_data('T' * 500, 'B' * 900, None, prof)
    assert json.loads(d['actions']) == []
    assert len(d['title']) == 120 and len(d['body']) == 300 and d['url'] == '/shop/rider/'
