#!/usr/bin/env python3
"""The pages and the bring-your-own-bot flow (token on the settings page, group bound with /bind <code>).
Fake Bot API, no network."""
import json, os, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(dir=os.path.join(HERE, '..'))
os.environ.update(VAR=TMP, WORK=TMP + '/work')
sys.path.insert(0, os.path.join(HERE, '..', 'content')); sys.path.insert(0, HERE)
import app, ctx, apikeys, tg, tgbot  # noqa: E402
from tgfake import Fake  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402
# the fake Bot API of bottest.py (its class only; bottest itself runs on import)
_src = open(os.path.join(HERE, 'bottest.py'), encoding='utf-8').read()
exec(_src[_src.index('GROUP = '):_src.index('# ---- end of the fake Bot API')])

ok = True
def check(name, cond, extra=''):
    global ok
    print(('PASS ' if cond else 'FAIL ') + name + (f'  [{extra}]' if not cond and extra else ''))
    ok = ok and bool(cond)

ctx.init_store(); ctx.APIKEYS = apikeys.ApiKeys()
fake = Fake(); fake.st = 'logged_out'
ctx.TGS = tg.Service(TMP, ctx.db, ctx.log, adapter=fake)        # not configured: bot-only user
api = BotAPI()
ctx.BOTS = tgbot.Bots(TMP, ctx.db, ctx.log, ctx.TGS, key_name=lambda kid: (ctx.APIKEYS.get(kid) or {}).get('name'),
                      call=api.call, autolisten=False)
A = ctx.APIKEYS.create('Claude Code')
srv = ThreadingHTTPServer(('127.0.0.1', 0), app.make_handler()); base = f'http://127.0.0.1:{srv.server_address[1]}'
threading.Thread(target=srv.serve_forever, daemon=True).start()

def get(path, key=None, body=None):
    h = {'Authorization': 'Bearer ' + key['key']} if key else {}
    data = json.dumps(body).encode() if body is not None else None
    if data: h['Content-Type'] = 'application/json'
    try:
        r = urllib.request.urlopen(urllib.request.Request(base + path, data=data, headers=h), timeout=30)
        return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

def form(path, **kv):
    class NR(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k): return None
    try:
        r = urllib.request.build_opener(NR).open(urllib.request.Request(base + path, data=urllib.parse.urlencode(kv).encode()), timeout=30)
        return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

# ---- pages before anything is set up
for p in ('/', '/settings', '/keys', '/api/help', '/tg'):
    code, b = get(p)
    check(f'{p} 200', code == 200, f'{code}')
code, b = get('/')
check('home shows the getting-started guide with both ways in', '开始使用' in b and '只用 Bot' in b and '登录 Telegram 账号' in b)
check('API key prefix', A['key'].startswith('inb_'))
code, b = get('/api/status', A)
st = json.loads(b)
check('status: telegram and bots only', set(st) == {'telegram', 'bots', 'platform'}, b[:200])
check('/api/ needs a key', get('/api/chats')[0] == 401)
check('removed forms are 404', form('/proxy/config', sub='https://x.invalid/s')[0] == 404 and form('/capture/start')[0] == 404)
code, b = get('/api/send', A, {'chat': 'somebody', 'text': 'x'})
check('a non-Telegram chat id is unknown', code in (400, 404) and 'unknown_chat' in b, f'{code} {b[:120]}')
check('an unknown source lists nothing', json.loads(get('/api/chats?source=other', A)[1]) == [])

# ---- bring your own bot
code, b = form('/bots/token', token='not a token')
check('a malformed token is refused', code == 400 and '格式不对' in b, f'{code}')
TOKEN = '7100000001:' + 'Y' * 35
code, _ = form('/bots/token', token=TOKEN)
check('token saved', code == 303, f'{code}')
d = json.load(open(TMP + '/tg_bots.json'))
check('token kept in tg_bots.json with no owner yet', d['bot']['token'] == TOKEN and d['bot']['owner'] is None and d['bot']['pasted'])
check('not ready before binding', not ctx.BOTS.ready())
code, b = get('/settings')
code_ = ctx.BOTS.bind_code()
check('settings shows the /bind command', code_ in b and '/bind@' in b, b[-600:])
check('the bind code is not in the API', code_ not in get('/api/status', A)[1] and code_ not in get('/api/bots', A)[1])
ctx.BOTS.set_config(setup=True)
check('setup_step waits for the binding', ctx.BOTS.setup_step() == 600 and '绑定' in ctx.BOTS.note, ctx.BOTS.note)
check('a pasted token never leaves the file', TOKEN not in ''.join(get(p, A)[1] for p in ('/api/status', '/api/bots', '/api/help')) and TOKEN not in get('/settings')[1])

OWNER = 4242
def push_bind(text, forum=True, from_id=OWNER):
    api.uid += 1
    api.updates.append({'update_id': api.uid, 'message': {'message_id': 900 + api.uid, 'date': int(time.time()), 'from': {'id': from_id},
                        'chat': {'id': GROUP, 'type': 'supergroup', 'is_forum': forum}, 'text': text}})
push_bind('/bind wrongcode')
ctx.BOTS.poll_once(0)
check('a wrong code does not bind', not ctx.BOTS.ready())
push_bind(f'/bind {code_}', forum=False)
ctx.BOTS.poll_once(0)
check('a group without topics is refused with a hint', not ctx.BOTS.ready() and '话题' in ctx.BOTS.note, ctx.BOTS.note)
push_bind(f'/bind@inbox_test_bot {code_}', from_id=OWNER)
ctx.BOTS.poll_once(0)
d = json.load(open(TMP + '/tg_bots.json'))
check('the right code binds the group', ctx.BOTS.ready() and d['group']['id'] == GROUP and d['bot']['owner'] == OWNER and 'bind' not in d, json.dumps(d)[:300])
check('a confirmation was sent to the group', any(s[0] == GROUP and '已绑定' in s[2] for s in api.sent))
code, b = get('/api/bots', A, {'purpose': '日报'})
t = json.loads(b)
check('an agent can open a topic', code == 200 and t['chat'].startswith('tgbot:'), b[:200])
code, b = get('/api/send', A, {'chat': t['chat'], 'text': '今天的简报'})
check('and write in it', code == 200 and json.loads(b)['status'] == 'sent', b[:200])
api.push(OWNER, '收到', thread=int(t['chat'][6:]))
api.push(9999, '别人', thread=int(t['chat'][6:]))
ctx.BOTS.poll_once(0)
code, b = get(f"/api/messages?chat={t['chat']}", A)
texts = [m['text'] for m in json.loads(b)]
check("only the owner's message is kept", '收到' in texts and '别人' not in texts, texts)
code, b = get('/')
check('home lists the agent topics before the account is logged in', 'agent 话题' in b, b[-400:])

srv.shutdown()
print('ALL PASS' if ok else 'FAILURES')
sys.exit(0 if ok else 1)
