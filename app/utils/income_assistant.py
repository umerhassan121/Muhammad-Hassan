"""Income Sources: awaaz / chat wala sawal-jawab (Gemini).

Sirf PARHTA hai: AI ko database nahi diya jata, sirf chhote "tools" jo figures wapas karte hain. Koi entry nahi
banti ya badalti. Is module mein Django import nahi (test Django ke baghair ho sakta hai); `requests` sirf
network call ke waqt import hota hai.

Flow: run_chat() -> ask_gemini() -> (AI tool bulaye) -> run_tool() -> dobara ask_gemini() -> jawab ka text.
"""
from datetime import date, timedelta

MAX_ROUNDS = 4            # AI kitni baar tools bula sakta hai ek sawal mein
MAX_QUESTION = 500
MAX_HISTORY_TURNS = 6
MAX_TURN_CHARS = 600
TIMEOUT = 25

API_URL = 'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
DEFAULT_MODEL = 'gemini-flash-latest'      # GEMINI_MODEL se badal sakte hain
FALLBACK_MODEL = 'gemini-flash-lite-latest'   # busy (503) par yeh try hota hai

PERIODS = ('today', 'yesterday', 'this_week', 'last_7_days', 'this_month', 'last_month', 'last_30_days',
           'this_year', 'custom')


class AssistantError(Exception):
    """Aisi ghalti jis ka message seedha user ko dikhaya ja sakta hai."""


# --------------------------------------------------------------------------- dates
def parse_date(text):
    try:
        return date.fromisoformat(str(text).strip()[:10])
    except (ValueError, TypeError):
        raise ValueError('date YYYY-MM-DD likhi hoti hai')


def resolve_period(period, today, start_date=None, end_date=None):
    """(start, end) inclusive. period: PERIODS mein se ek; 'custom' mein start_date / end_date (YYYY-MM-DD)."""
    p = (period or 'this_month').strip().lower()
    if p == 'today':
        return today, today
    if p == 'yesterday':
        y = today - timedelta(days=1)
        return y, y
    if p == 'this_week':
        return today - timedelta(days=today.weekday()), today
    if p == 'last_7_days':
        return today - timedelta(days=6), today
    if p == 'this_month':
        return today.replace(day=1), today
    if p == 'last_month':
        last = today.replace(day=1) - timedelta(days=1)
        return last.replace(day=1), last
    if p == 'last_30_days':
        return today - timedelta(days=29), today
    if p == 'this_year':
        return today.replace(month=1, day=1), today
    if p == 'custom':
        if not start_date or not end_date:
            raise ValueError('custom period mein start_date aur end_date chahiye')
        s, e = parse_date(start_date), parse_date(end_date)
        if s > e:
            raise ValueError('start_date end_date se baad ki hai')
        return s, e
    raise ValueError('period samajh nahi aaya: %s' % period)


# --------------------------------------------------------------------------- prompt and tools
def system_prompt(today, voice):
    how = ('This message was SPOKEN by the user (voice).' if voice
           else 'This message was TYPED by the user.')
    return (
        "You are the assistant of a small business in Pakistan (income sources, sales, customer dues, stock). "
        "Today is %s. %s\n"
        "Rules:\n"
        "1. Answer ONLY from numbers returned by your tools. Never guess or invent a number. If the tools cannot "
        "give the information, say so plainly (for example profit by customer or Milan checks are not available yet).\n"
        "2. Money is in Rs. 'Nafa' means profit, 'amdani / income' is income, 'kharcha / expense' is expense. "
        "A source can have child sources; the 'total_*' figures already include the children, 'own_*' do not.\n"
        "3. You can only READ. You cannot create, change or delete any entry. If asked to, say that you cannot "
        "do that yet and that the user must use Daily Entry.\n"
        "4. Keep the answer short (2-4 sentences): it may be read aloud on a phone. No tables, no markdown, "
        "no bullet symbols.\n"
        "5. Language: if the user wrote in Urdu script or the message was spoken, reply in Urdu script "
        "(\u0627\u0631\u062f\u0648) and write numbers as digits. If the user wrote Roman Urdu, reply in Roman Urdu. "
        "If the user wrote English, reply in English.\n"
        "6. If the question is unclear, ask ONE short question. If a period is not mentioned, use this month and "
        "say which period you used."
        % (today.isoformat(), how))


def tool_declarations():
    period = {'type': 'string', 'enum': list(PERIODS),
              'description': 'Time range. Use custom only with start_date and end_date.'}
    dates = {
        'start_date': {'type': 'string', 'description': 'YYYY-MM-DD, only for period=custom'},
        'end_date': {'type': 'string', 'description': 'YYYY-MM-DD, only for period=custom'},
    }
    return [{'functionDeclarations': [
        {'name': 'sources_summary',
         'description': 'Income, expense and profit of EVERY active income source for a period '
                        '(own figures and totals including children), with parent and link type.',
         'parameters': {'type': 'object', 'properties': {'period': period, **dates}}},
        {'name': 'daily_profit',
         'description': 'Day by day income, expense and profit of one source (including its children) '
                        'for a period of at most 92 days.',
         'parameters': {'type': 'object',
                        'properties': {'source_name': {'type': 'string', 'description': 'Name (or part of the name) of the source'},
                                       'period': period, **dates},
                        'required': ['source_name']}},
        {'name': 'pending_entries',
         'description': 'Active manual sources that have NO entry on a given day, with the date of their last entry.',
         'parameters': {'type': 'object',
                        'properties': {'day': {'type': 'string', 'description': 'YYYY-MM-DD; default today'}}}},
        {'name': 'sales_summary',
         'description': 'Total shop sales (number of bills and amount after discount) for a period. Default today.',
         'parameters': {'type': 'object', 'properties': {'period': period, **dates}}},
        {'name': 'customer_dues',
         'description': 'Money customers still owe (udhaar): total and the largest ones, or one customer by name.',
         'parameters': {'type': 'object', 'properties': {'customer_name': {'type': 'string'}}}},
        {'name': 'low_stock',
         'description': 'Products whose stock is below their minimum level.',
         'parameters': {'type': 'object', 'properties': {}}},
    ]}]


# --------------------------------------------------------------------------- history / parsing
def trim_history(history):
    """[{'role': 'user'|'assistant', 'text': str}] -> last turns in Gemini format; bad items are dropped."""
    out = []
    for h in (history or [])[-MAX_HISTORY_TURNS:]:
        if not isinstance(h, dict):
            continue
        text = str(h.get('text') or '').strip()[:MAX_TURN_CHARS]
        role = 'model' if h.get('role') == 'assistant' else 'user' if h.get('role') == 'user' else None
        if text and role:
            out.append({'role': role, 'parts': [{'text': text}]})
    while out and out[0]['role'] != 'user':      # Gemini: baat user se shuru honi chahiye
        out.pop(0)
    return out


def extract(resp):
    """Gemini response -> ('calls', [(name, args)], model_content) | ('text', text, model_content)."""
    if not isinstance(resp, dict):
        raise AssistantError('Gemini ka jawab samajh nahi aaya.')
    cands = resp.get('candidates') or []
    if not cands:
        reason = (resp.get('promptFeedback') or {}).get('blockReason')
        raise AssistantError('Gemini ne jawab nahi diya%s.' % (' (%s)' % reason if reason else ''))
    content = cands[0].get('content') or {}
    parts = content.get('parts') or []
    calls = [(p['functionCall'].get('name', ''), p['functionCall'].get('args') or {})
             for p in parts if isinstance(p, dict) and p.get('functionCall')]
    if calls:
        return 'calls', calls, {'role': 'model', 'parts': parts}
    text = ''.join(p.get('text', '') for p in parts if isinstance(p, dict) and not p.get('thought')).strip()
    return 'text', text, content


def run_chat(question, history, voice, today, run_tool, call):
    """Ek sawal ka jawab (text). run_tool(name, args) -> JSON-safe dict. call(system, contents, tools) -> response."""
    question = str(question or '').strip()[:MAX_QUESTION]
    if not question:
        raise AssistantError('Sawal khali hai.')
    contents = trim_history(history) + [{'role': 'user', 'parts': [{'text': question}]}]
    system, tools = system_prompt(today, voice), tool_declarations()
    for _ in range(MAX_ROUNDS + 1):
        kind, payload, model_content = extract(call(system, contents, tools))
        if kind == 'text':
            if not payload:
                raise AssistantError('Gemini ne khali jawab diya, dobara poochein.')
            return payload
        contents.append(model_content)            # parts jaise aaye waise wapas (thoughtSignature samet)
        responses = []
        for name, args in payload:
            try:
                result = run_tool(name, args)
            except Exception as exc:               # tool ki ghalti AI ko batao, crash nahi
                result = {'error': str(exc)}
            responses.append({'functionResponse': {'name': name, 'response': {'result': result}}})
        contents.append({'role': 'user', 'parts': responses})
    raise AssistantError('Jawab banane mein bohat waqt laga, sawal chhota karke dobara poochein.')


# --------------------------------------------------------------------------- network
def ask_gemini(api_key, model, system, contents, tools):
    """Ek generateContent call. Key sirf header mein jati hai, kabhi log ya message mein nahi."""
    import requests

    if not api_key:
        raise AssistantError('GEMINI_API_KEY set nahi hai (server ki .env mein lagayein).')
    body = {'systemInstruction': {'parts': [{'text': system}]}, 'contents': contents, 'tools': tools}
    import time

    # 503 / 500 = Google ka server busy: pehle wahi model 2 dafa dobara, phir halka (lite) model.
    models = [model or DEFAULT_MODEL, model or DEFAULT_MODEL, FALLBACK_MODEL]
    r = None
    last_exc = None
    for i, m in enumerate(models):
        try:
            r = requests.post(API_URL.format(model=m), json=body, timeout=TIMEOUT,
                              headers={'x-goog-api-key': api_key, 'Content-Type': 'application/json'})
        except requests.RequestException as exc:
            # timeout / connection toot'na bhi dobara try hota hai (Google busy ho to jawab der se aata hai)
            r = None
            last_exc = exc
        if r is not None and r.status_code not in (500, 503):
            break
        if i < len(models) - 1:
            time.sleep(1.5 * (i + 1))
    if r is None:
        raise AssistantError('Gemini tak pohnch nahi saka (%s). Internet check karein ya thori der baad try karein.'
                             % type(last_exc).__name__)
    if r.status_code in (500, 503):
        raise AssistantError('Gemini abhi bohat busy hai, 1-2 minute baad dobara try karein.')
    if r.status_code == 429:
        raise AssistantError('Gemini ki free limit abhi poori ho gayi hai, thori der baad try karein.')
    if r.status_code >= 400:
        try:
            msg = (r.json().get('error') or {}).get('message', '')
        except ValueError:
            msg = ''
        raise AssistantError('Gemini error %s: %s' % (r.status_code, msg[:200] or 'maloom nahi'))
    try:
        return r.json()
    except ValueError:
        raise AssistantError('Gemini ka jawab samajh nahi aaya.')
