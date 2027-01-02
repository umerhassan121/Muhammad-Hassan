"""Income Sources awaaz/chat assistant - pure tests (Django aur network ke baghair)."""
import importlib.util
from datetime import date

ROOT = __file__.replace('tests/test_income_assistant_pure.py', '')
spec = importlib.util.spec_from_file_location('ia_', ROOT + 'app/utils/income_assistant.py')
ia = importlib.util.module_from_spec(spec); spec.loader.exec_module(ia)

T = date(2026, 12, 3)      # Thursday

# ---- resolve_period
assert ia.resolve_period('today', T) == (T, T)
assert ia.resolve_period('yesterday', T) == (date(2026, 12, 2), date(2026, 12, 2))
assert ia.resolve_period('this_week', T) == (date(2026, 11, 30), T)          # Monday .. today
assert ia.resolve_period('last_7_days', T) == (date(2026, 11, 27), T)
assert ia.resolve_period('this_month', T) == (date(2026, 12, 1), T)
assert ia.resolve_period(None, T) == (date(2026, 12, 1), T)                   # default
assert ia.resolve_period('last_month', T) == (date(2026, 11, 1), date(2026, 11, 30))
assert ia.resolve_period('last_month', date(2026, 1, 15)) == (date(2025, 12, 1), date(2025, 12, 31))
assert ia.resolve_period('last_30_days', T) == (date(2026, 11, 4), T)
assert ia.resolve_period('this_year', T) == (date(2026, 1, 1), T)
assert ia.resolve_period('custom', T, '2026-11-05', '2026-11-20') == (date(2026, 11, 5), date(2026, 11, 20))
for bad in (('custom', None, None), ('custom', '2026-12-05', '2026-12-01'), ('custom', 'abc', '2026-12-01'), ('weird', None, None)):
    try:
        ia.resolve_period(bad[0], T, bad[1], bad[2]); raise SystemExit('should fail: %r' % (bad,))
    except ValueError:
        pass

# ---- system prompt / tools
assert '2026-12-03' in ia.system_prompt(T, False) and 'SPOKEN' in ia.system_prompt(T, True)
assert 'TYPED' in ia.system_prompt(T, False)
names = [f['name'] for f in ia.tool_declarations()[0]['functionDeclarations']]
assert names == ['sources_summary', 'daily_profit', 'pending_entries', 'sales_summary', 'customer_dues', 'low_stock']

# ---- trim_history
h = [{'role': 'assistant', 'text': 'x'}, {'role': 'user', 'text': 'a'}, {'role': 'assistant', 'text': 'b'},
     {'role': 'bad', 'text': 'z'}, 'junk', {'role': 'user', 'text': '   '}]
out = ia.trim_history(h)
assert [c['role'] for c in out] == ['user', 'model'] and out[0]['parts'][0]['text'] == 'a'   # starts with user, junk dropped
assert len(ia.trim_history([{'role': 'user', 'text': 'q%d' % i} for i in range(20)])) <= ia.MAX_HISTORY_TURNS
assert len(ia.trim_history([{'role': 'user', 'text': 'x' * 5000}])[0]['parts'][0]['text']) == ia.MAX_TURN_CHARS
assert ia.trim_history(None) == []

# ---- extract
k, txt, c = ia.extract({'candidates': [{'content': {'parts': [{'text': 'Salam '}, {'text': 'ji'}]}}]})
assert (k, txt) == ('text', 'Salam ji')
k, txt, c = ia.extract({'candidates': [{'content': {'parts': [{'text': 'soch', 'thought': True}, {'text': 'jawab'}]}}]})
assert txt == 'jawab'                                                         # thought hissa nahi dikhta
parts = [{'functionCall': {'name': 'sources_summary', 'args': {'period': 'today'}}, 'thoughtSignature': 'SIG'}]
k, calls, mc = ia.extract({'candidates': [{'content': {'parts': parts}}]})
assert k == 'calls' and calls == [('sources_summary', {'period': 'today'})] and mc['parts'][0]['thoughtSignature'] == 'SIG'
for bad in ({}, {'candidates': []}, {'promptFeedback': {'blockReason': 'SAFETY'}}, 'x'):
    try:
        ia.extract(bad); raise SystemExit('should fail')
    except ia.AssistantError:
        pass

# ---- run_chat with a fake model
def text_resp(t):
    return {'candidates': [{'content': {'role': 'model', 'parts': [{'text': t}]}}]}

def call_resp(name, args, sig='S'):
    return {'candidates': [{'content': {'role': 'model', 'parts': [{'functionCall': {'name': name, 'args': args}, 'thoughtSignature': sig}]}}]}

# (a) direct answer
seen = []
def call_a(system, contents, tools):
    seen.append((system, contents)); return text_resp('Theek hai')
assert ia.run_chat(' kya haal? ', [], False, T, lambda n, a: {}, call_a) == 'Theek hai'
assert seen[0][1] == [{'role': 'user', 'parts': [{'text': 'kya haal?'}]}]

# (b) tool call then answer; signature is sent back unchanged; tool result reaches the model
log, rounds = [], []
def call_b(system, contents, tools):
    rounds.append([dict(c) for c in contents])
    return call_resp('sources_summary', {'period': 'today'}) if len(rounds) == 1 else text_resp('Nafa 200 hai')
def tool_b(name, args):
    log.append((name, args)); return {'profit': 200}
assert ia.run_chat('nafa?', [{'role': 'user', 'text': 'pehle'}, {'role': 'assistant', 'text': 'jawab'}], True, T, tool_b, call_b) == 'Nafa 200 hai'
assert log == [('sources_summary', {'period': 'today'})]
second = rounds[1]
assert second[-2]['role'] == 'model' and second[-2]['parts'][0]['thoughtSignature'] == 'S'
assert second[-1] == {'role': 'user', 'parts': [{'functionResponse': {'name': 'sources_summary', 'response': {'result': {'profit': 200}}}}]}
assert len(second) == 5                                                       # 2 history + question + call + response

# (c) a failing tool does not crash; the error goes to the model
def call_c(system, contents, tools):
    if len(contents) == 1:
        return call_resp('daily_profit', {'source_name': 'X'})
    assert contents[-1]['parts'][0]['functionResponse']['response']['result'] == {'error': 'nahi mila'}
    return text_resp('Source nahi mila')
def tool_c(n, a):
    raise ValueError('nahi mila')
assert ia.run_chat('x', None, False, T, tool_c, call_c) == 'Source nahi mila'

# (d) endless tool calling is stopped
calls_made = []
def call_d(system, contents, tools):
    calls_made.append(1); return call_resp('sources_summary', {})
try:
    ia.run_chat('x', None, False, T, lambda n, a: {}, call_d); raise SystemExit('should stop')
except ia.AssistantError:
    pass
assert len(calls_made) == ia.MAX_ROUNDS + 1

# (e) empty question / empty model answer
for q in ('', '   ', None):
    try:
        ia.run_chat(q, None, False, T, lambda n, a: {}, call_a); raise SystemExit('should fail')
    except ia.AssistantError:
        pass
try:
    ia.run_chat('x', None, False, T, lambda n, a: {}, lambda s, c, t: text_resp('')); raise SystemExit('should fail')
except ia.AssistantError:
    pass

# (f) long question is cut
ia.run_chat('a' * 3000, None, False, T, lambda n, a: {}, call_a)
assert len(seen[-1][1][-1]['parts'][0]['text']) == ia.MAX_QUESTION

# (g) no key -> friendly error, no network
try:
    ia.ask_gemini('', 'm', 's', [], []); raise SystemExit('should fail')
except ia.AssistantError as e:
    assert 'GEMINI_API_KEY' in str(e)
print('income_assistant pure tests OK')
