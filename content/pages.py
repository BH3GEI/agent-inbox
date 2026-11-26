"""The phone-sized web pages. Static CSS / JS live in web/."""
import html, json, os, threading, time
import urllib.parse
from urllib.parse import parse_qs

import ctx, tg, runenv, tgbot
from api import agent_line, api, draft_list, rows_json
from ctx import db


WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web')

def _asset(name):
    with open(os.path.join(WEB, name), encoding='utf-8') as f:
        return f.read()

def drafts_html(drafts):
    if not drafts:
        return ''
    out = ['<div class="drafts"><h4 class="dh">建议回复 <span class="sub">agent 起草，复制、发送或忽略</span></h4>']
    for d in drafts:
        out.append(f'<div class="draft"><div class="sub">给 {html.escape(d["chat_name"])}</div>'
                   f'<div class="db">{html.escape(d["body"])}</div>'
                   + (f'<div class="sub">{html.escape(d["note"])}</div>' if d['note'] else '') +
                   f'<div class="da"><button class="pri" type="button" onclick="cpdraft(this)" data-t="{html.escape(d["body"], quote=True)}">复制</button>'
                   + (f'<form class="inline two" method="post" action="/tg/send"><input type="hidden" name="id" value="{d["id"]}">'
                      f'<button class="pri" data-ask="再点一次：发给 {html.escape(d["chat_name"])}">发送</button></form>' if tg.is_tg(d['chat']) else '') +
                   f'<form class="inline two" method="post" action="/drafts/dismiss">'
                   f'<input type="hidden" name="id" value="{d["id"]}"><button data-ask="确认不再显示">忽略</button></form>'
                   f'<span class="sub" style="margin-left:8px">{fmt(d["created"])}</span></div></div>')
    return ''.join(out) + '</div>' + DRAFT_JS + TWO_JS

DRAFT_JS = '<script>' + _asset('drafts.js') + '</script>'

# ---------------- web ----------------
CSS = _asset('style.css')

AUTO_JS = '<script>' + _asset('auto.js') + '</script>'

def auto_toggle():
    return '<button type="button" class="tab2" id="autot" style="margin:0">自动刷新</button>'

LOAD_HTML = _asset('loading.html')

def page(title, body, auto=''):
    js = AUTO_JS.replace('__QUERY__', auto) if auto else ''
    return (f'<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html.escape(title)}</title><style>{CSS}</style></head><body><main>{body}{js}</main>{LOAD_HTML}</body></html>')

def fmt(ts):
    return time.strftime('%m-%d %H:%M', time.localtime(ts)) if ts else '-'

TWO_JS = '<script>' + _asset('two.js') + '</script>'

RELOAD_JS = '<script>setTimeout(function(){if(!window.__leaving)location.reload()},5000)</script>'

def refresh_btn(to):
    return (f'<form class="inline" method="post" action="/refresh"><input type="hidden" name="to" value="{html.escape(to, quote=True)}">'
            '<button class="btn" type="submit" style="margin:0">刷新</button></form>')

OLDER_JS = '<script>' + _asset('older.js') + '</script>'
SYNC_JS = '<script>' + _asset('sync.js') + '</script>'
FOLD_JS = '<script>' + _asset('fold.js') + '</script>'

def snippet(text, q, width=70):
    """The text around the first match, with the match highlighted."""
    t = text or ''
    i = t.lower().find(q.lower()) if q else -1
    if i < 0:
        return html.escape(t[:120])
    a, b = max(0, i - width // 3), min(len(t), i + len(q) + width)
    return (('…' if a > 0 else '') + html.escape(t[a:i]) + '<mark>' + html.escape(t[i:i + len(q)]) + '</mark>'
            + html.escape(t[i + len(q):b]) + ('…' if b < len(t) else ''))

def tgsearch_page(q):
    out = [topbar('tg'), f'<form action="/tgsearch"><input name="q" value="{html.escape(q)}" placeholder="在 Telegram 里搜全部历史"></form>']
    if q.strip():
        try:
            hits = ctx.TGS.search_live(q, None, 50)
        except tg.TGError as e:
            out.append(f'<div class="err">{html.escape(e.msg)}' + (f'（{e.retry_after} 秒后再试）' if e.retry_after else '') + '</div>')
            hits = []
        else:
            out.append('<p class="sub">Telegram 全部历史里的命中（现查，没有存进库里）</p>')
        for r in hits:
            out.append(f'<a class="row" href="/chat?c={urllib.parse.quote(r["chat"])}" data-title="{html.escape(r["chat_name"], quote=True)}"><div>{snippet(r["text"], q)}</div>'
                       f'<div class="sub">{html.escape(r["chat_name"])} · {fmt(r["ts"])}' + (f' · {html.escape(r["sender"])}' if r['sender'] else '') + '</div></a>')
        if not hits and 'err' not in ''.join(out):
            out.append('<p class="sub">没有找到。</p>')
        elif len(hits) >= 50:
            out.append('<p class="sub">只显示最新的 50 条命中；关键词再具体一点会更准。</p>')
    return page('搜 Telegram', ''.join(out))

def search_html(q, source):
    """Chats whose name matches, then messages whose text matches."""
    out = []
    hits = api('/api/search', {'q': [q], 'source': [source], 'limit': ['50']})
    for r in hits:
        out.append(f'<a class="row" href="/chat?c={urllib.parse.quote(r["chat"])}&around={r["id"]}#m{r["id"]}" data-title="{html.escape(r["chat_name"], quote=True)}"><div>{snippet(r["text"], q)}</div>'
                   f'<div class="sub">{html.escape(r["chat_name"])} · {fmt(r["ts"])}</div></a>')
    if not out:
        out.append('<p class="sub">没有找到。</p>')
    elif len(hits) >= 50:
        out.append('<p class="sub">只显示最新的 50 条命中。</p>')
    return ''.join(out)

PINNED = ('tg:me',)    # Saved Messages: shown first in the page list only

def pin_first(rows):
    """Display order only: nothing is stored and the API keeps its time order. sorted() is stable."""
    return sorted(rows, key=lambda r: 0 if r['chat'] in PINNED else 1)

def pin_tag(r):
    return ' <span class="sub">置顶</span>' if r['chat'] in PINNED else ''

def topbar(active):
    return (f'<div class="top"><b>{runenv.app_name()}</b><span>{refresh_btn("/")} <a class="btn" href="/settings">设置</a> <a class="btn" href="/keys">API key</a></span></div>')

TG_BG = {'running': False, 'error': ''}

RELOAD3_JS = '<script>setTimeout(function(){if(!window.__leaving)location.reload()},3000)</script>'

def _tg_refresh_bg():
    if TG_BG['running']:
        return
    TG_BG['running'] = True
    def go():
        try:
            ctx.TGS.dialogs(force=True); TG_BG['error'] = ''
        except tg.TGError as e:
            TG_BG['error'] = e.msg
        finally:
            TG_BG['running'] = False
    threading.Thread(target=go, daemon=True).start()

SYNC = {}                  # chat id -> {'running', 'at', 'error', 'retry_after'}
SYNC_LOCK = threading.Lock()

def start_sync(cid, force=False):
    """Read a Telegram chat in the background (at most one read per chat at a time)."""
    with SYNC_LOCK:
        st = SYNC.setdefault(cid, {'running': False, 'at': 0, 'error': '', 'retry_after': None})
        if st['running'] or (not force and time.time() - st['at'] < 5):
            return st
        st['running'] = True
    def go():
        try:
            ctx.TGS.fetch(cid, force=force)
            st['error'], st['retry_after'] = '', None
        except tg.TGError as e:
            st['error'], st['retry_after'] = e.msg, e.retry_after
        except Exception as e:
            st['error'], st['retry_after'] = str(e)[:120], None
        finally:
            st['at'] = time.time(); st['running'] = False
    threading.Thread(target=go, daemon=True).start()
    return st

def sync_part(q):
    """GET /sync (page only): start a background read if due, and return the messages stored after `after`."""
    cid = q.get('c', [''])[0]
    try:
        after = int(q.get('after', ['0'])[0] or 0)
    except ValueError:
        after = 0
    if tg.is_tg(cid):
        start_sync(cid, force=q.get('force', [''])[0] == '1')
    c = db()
    try:
        rows = c.execute('select m.*, coalesce(ch.name, m.chat) name from msgs m left join chats ch on ch.chat=m.chat '
                         'where m.chat=? and m.id>? order by m.ts, m.id limit 500', (cid, after)).fetchall()
        top = c.execute('select coalesce(max(id),0) from msgs where chat=?', (cid,)).fetchone()[0]
    finally:
        c.close()
    st = SYNC.get(cid) or {}
    return {'html': ''.join(msg_html(r) for r in rows_json(rows)), 'maxid': top, 'running': bool(st.get('running')),
            'error': st.get('error') or '', 'retry_after': st.get('retry_after')}

def bots_fold():
    """The agent topics as one folded row at the top of the Telegram tab (display only)."""
    topics = ctx.BOTS.list() if ctx.BOTS else []
    if not topics:
        return ''
    c = db()
    open_rows, closed_rows, latest = [], [], (0, '')
    try:
        for t in topics:
            m = c.execute('select ts, text from msgs where chat=? order by ts desc, id desc limit 1', (t['chat'],)).fetchone()
            last_in = c.execute("select coalesce(max(id),0) from msgs where chat=? and sender != '我'", (t['chat'],)).fetchone()[0]
            if m and m['ts'] > latest[0]:
                latest = (m['ts'], f"{t['name']}：{(m['text'] or '')[:30]}")
            row = (f'<a class="row" href="/chat?c={urllib.parse.quote(t["chat"])}" data-chat="{html.escape(t["chat"])}" data-last="{last_in}" data-title="{html.escape(t["name"], quote=True)}">'
                   f'<div>{html.escape(t["name"])}</div><div class="sub">{fmt(t["last_activity"])}' +
                   (f' · {html.escape((m["text"] or "")[:40])}' if m else '') + '</div></a>')
            (closed_rows if t['status'] == 'closed' else open_rows).append(row)
    finally:
        c.close()
    closed = (f'<div class="fold sub" id="closedfold"><div><span class="arrow">▶</span>已结束 {len(closed_rows)} 个</div></div>'
              f'<div id="closedlist" hidden>{"".join(closed_rows)}</div>') if closed_rows else ''
    return (f'<div class="fold" id="botfold"><div><span class="arrow">▶</span>agent 话题 <span class="sub">{len(open_rows)} 个进行中</span>'
            f'<span class="badge" id="botnew" hidden></span><div class="sub">{html.escape(latest[1]) if latest[0] else "还没有消息"}</div></div>'
            f'<span class="sub">{fmt(latest[0]) if latest[0] else ""}</span></div><div id="botlist" hidden>{"".join(open_rows)}{closed}</div>' + FOLD_JS)

def tg_home(q):
    s = q.get('q', [''])[0].lower()
    out = [topbar('tg')]
    st = ctx.TGS.status()
    if not st['configured'] or (not st['has_session'] and st['state'] != 'ready'):
        return page(runenv.app_name(), ''.join(out) + welcome(st), 'tab=tg')
    rows, at = ctx.TGS.cached_dialogs()
    if not rows or time.time() - at > 300:
        _tg_refresh_bg()
    out.append(f'<form><input name="q" value="{html.escape(s)}" placeholder="搜会话"></form>')
    if TG_BG['error']:
        out.append(f'<div class="err">{html.escape(TG_BG["error"])}</div>')
    out.append(drafts_html([d for d in draft_list() if tg.is_tg(d['chat'])]))
    s = s.lstrip('@')
    dup = ctx.BOTS.user_side_chats() if ctx.BOTS else set()      # the pool bots are shown in the folded row instead
    shown = [r for r in rows if r['chat'] not in dup and (not s or s in (r['name'] or '').lower() or s in (r['username'] or '').lower())]
    raw_q = q.get('q', [''])[0].strip()
    pinned = [r for r in pin_first(shown) if r['chat'] in PINNED]
    for i, r in enumerate(pinned + [r for r in shown if r['chat'] not in PINNED] + [None]):
        if i == len(pinned) and not raw_q:
            out.append(bots_fold())
        if r is None:
            break
        mark = {'u': '', 'g': '群 · ', 'c': '频道 · ', 'me': ''}.get(r['kind'], '')
        out.append(f'<a class="row" href="/chat?c={html.escape(r["chat"])}" data-title="{html.escape(r["name"] or r["chat"], quote=True)}"><div>{html.escape(r["name"] or r["chat"])}{pin_tag(r)}</div>'
                   f'<div class="sub">{mark}{fmt(r["last_ts"])}' + (f' · 已读取 {r["n"]} 条' if r['n'] else '') + '</div></a>')
    if raw_q and shown:
        out.append('<p class="sub" style="margin-top:10px">会话</p>')
    if not shown and not raw_q:
        out.append('<p class="sub">' + ('正在读取会话列表…' if TG_BG['running'] or not rows else '没有匹配的会话') + '</p>')
    if raw_q:
        out.append('<p class="sub" style="margin-top:14px">消息（只搜已经读取过的会话）</p>' + search_html(raw_q, 'telegram'))
        out.append(f'<p><a class="btn" href="/tgsearch?q={urllib.parse.quote(raw_q)}">在 Telegram 里搜全部历史 →</a></p>')
    sent = ctx.TGS.sent_log()
    if sent:
        out.append('<details style="margin-top:18px"><summary class="na" style="cursor:pointer">已发送（最近 30 条）</summary>' +
                   ''.join(f'<div class="m"><span class="sub">{fmt(x["ts"])} · {html.escape(x["chat_name"] or x["chat"])} · '
                           f'{"直接发送" if x["via"] == "direct" else "你确认后发送"}</span><br>{html.escape(x["body"])}</div>' for x in sent) +
                   '</details>')
    out.append(f'<p class="sub">{auto_toggle()}' + (' · 正在更新会话列表…' if TG_BG['running'] else '') + '</p>')
    # while the list is being read, check every 2 s instead of 10 s; the page reloads once, when it is ready
    return page('Telegram', ''.join(out), 'tab=tg' + ('&fast=1' if TG_BG['running'] else ''))

def welcome(st):
    """Store edition, before the Telegram account is logged in: what this app is and the two ways to start."""
    sm = ctx.BOTS.summary() if ctx.BOTS else {'ready': False}
    out = []
    if sm['ready']:
        out.append(bots_fold() or '<p class="sub">对话群已就绪，agent 开的话题会显示在这里。</p>')
    out.append('<div class="card"><h3 style="margin-top:0">开始使用</h3>'
               '<p>本应用把你的 Telegram 会话收进一个收件箱：手机上翻看、搜索，给 agent 提供只读 JSON 接口；'
               'agent 写的回复先进草稿箱，你确认后才会发出。</p>'
               '<ol><li><b>登录 Telegram 账号</b>（完整功能）：在 my.telegram.org 申请 api_id 和 api_hash，填进设置页后扫码登录。'
               '会话列表、消息、搜索、草稿都依赖它。</li>'
               '<li><b>只用 Bot</b>（只和 agent 对话）：在 @BotFather 建一个 bot，把 token 填进设置页，再按提示把 bot 拉进你的话题群。'
               'agent 在群里每个任务开一个话题，消息推到你手机上。</li>'
               '<li>在「API key」页给每个 agent 建一个 key，复制说明给它。</li></ol>'
               + ('' if st['configured'] else '<p class="sub">盒子连不上 Telegram 时，在设置页填一个代理地址（socks5:// 或 http://）。</p>') +
               '<p><a class="btn pri" href="/settings">去设置</a> <a class="btn" href="/keys">API key</a></p></div>')
    if st['configured']:
        out.insert(0, '<div class="card"><p>Telegram 账号还没有登录。</p><p><a class="btn" href="/settings">去设置，扫码登录</a></p></div>')
    return ''.join(out)

def chat(q):
    cid = q.get('c', [''])[0]
    c = db()
    name = (c.execute('select name from chats where chat=?', (cid,)).fetchone() or [cid])[0]
    c.close()
    isbot = tgbot.is_bot(cid)
    back = '/'
    here = '/chat?c=' + urllib.parse.quote(cid)
    out = [f'<div class="top"><a class="sub back" href="{back}">← 返回</a><span>{auto_toggle()} {refresh_btn(here)}</span></div><h3>{html.escape(name)}</h3>']
    if isbot and ctx.BOTS:
        t = ctx.BOTS.get(cid) or {}
        out.append(f"<p class=\"sub\">{html.escape(t.get('holder_name') or '')} 开的话题 · 用途：{html.escape(t.get('purpose') or '')} · "
                   f"{'已结束' if t.get('closed') else '进行中'} · 最后活动 {fmt(t.get('last_activity'))}</p>")
    out.append(drafts_html(draft_list(chat=cid)))
    params = {'chat': [cid], 'limit': ['300']}
    around = q.get('around', [''])[0]
    if around.isdigit():
        # the window around a search hit, by time (ids do not follow time for history filled in later)
        c = db()
        t = c.execute('select ts, id from msgs where id=?', (int(around),)).fetchone()
        lo = c.execute('select min(ts) from (select ts from msgs where chat=? and (ts < ? or (ts = ? and id < ?)) '
                       'order by ts desc, id desc limit 100)', (cid, t['ts'], t['ts'], t['id'])).fetchone()[0] if t else None
        c.close()
        if t:
            params = {'chat': [cid], 'since': [str((lo if lo is not None else t['ts']) - 1)], 'limit': ['300']}
        out.append(f'<p class="sub"><a class="file" href="/chat?c={urllib.parse.quote(cid)}">跳到最新消息 ↓</a></p>')
    if tg.is_tg(cid):
        start_sync(cid)             # never wait for Telegram here: the page shows the cache now, sync.js adds what arrives
        params['live'] = ['0']
    c = db(); top = c.execute('select coalesce(max(id),0) from msgs where chat=?', (cid,)).fetchone()[0]; c.close()
    rows = sorted(api('/api/messages', params), key=lambda r: (r['ts'], r['id']))
    out.append(f'<div id="olderbar" class="sub" style="text-align:center;height:22px;line-height:22px"></div>'
               f'<div id="msgs" data-chat="{html.escape(cid, quote=True)}" data-maxid="{top}">')
    for r in rows:
        out.append(msg_html(r))
    waiting = '正在从 Telegram 读取最近的消息…' if tg.is_tg(cid) and not rows else ''
    out.append(f'</div><div id="syncnote" class="sub syncnote"{"" if waiting else " hidden"}>{waiting}</div>' + OLDER_JS + SYNC_JS)
    if isbot:      # remember what has been read, for the unread badge on the folded bot row
        out.append(f"<script>try{{localStorage.setItem({json.dumps('inb_seen_' + cid)},'{top}')}}catch(e){{}}</script>")
    return page(name, ''.join(out), 'tab=chat&c=' + urllib.parse.quote(cid))

def msg_html(r):
    return (f'<div class="m" id="m{r["id"]}" data-ts="{r["ts"]}" data-id="{r["id"]}"><span class="sub">{fmt(r["ts"])}</span> '
            f'<span class="w">{html.escape(r["sender"] or "")}</span>：{media_html(r)}</div>')

def older_page(cid, ts, mid, n=100):
    """The `n` messages just before (ts, id), oldest first, as HTML. Telegram chats read further back on demand."""
    def rows_before():
        c = db()
        try:
            return c.execute('select m.*, coalesce(ch.name, m.chat) name from msgs m left join chats ch on ch.chat=m.chat '
                             'where m.chat=? and (m.ts < ? or (m.ts = ? and m.id < ?)) order by m.ts desc, m.id desc limit ?',
                             (cid, ts, ts, mid, n + 1)).fetchall()
        finally:
            c.close()
    rows = rows_before()
    istg = tg.is_tg(cid)
    if istg and len(rows) <= n and not ctx.TGS.at_start(cid):
        ctx.TGS.fetch_older(cid, n)                   # may raise TGError (rate limit etc.)
        rows = rows_before()
    more = len(rows) > n or (istg and not ctx.TGS.at_start(cid) and bool(rows))
    rows = rows[:n][::-1]
    return {'html': ''.join(msg_html(r) for r in rows_json(rows)), 'more': more, 'count': len(rows)}

def media_html(r):
    text = html.escape(r['text'] or '')
    mj = r.get('media')
    if not mj:
        return text
    u = f"/media/{r['id']}"
    if not mj['available'] and tg.is_tg(r['chat']):
        return f'{text} <a class="file" href="{u}">下载</a>'
    if not mj['available']:
        return f'{text} <span class="na">（原件未下载）</span>'
    if mj['kind'] == 'file':
        return f'<a class="file" href="{u}">{text}</a>'
    if mj['kind'] == 'voice':
        return f'{text}<audio class="pic" controls preload="none" src="{u}"></audio>'
    img = f'<img loading="lazy" src="{u}?thumb=1" alt="{text}">'
    if mj['kind'] == 'video':
        if mj['available'] == 'full':
            return f'<a class="file" href="{u}">{text}</a><a class="pic" href="{u}">{img}</a>'
        return f'{text} <span class="na">（只有封面）</span><span class="pic">{img}</span>'
    return f'<a class="pic" href="{u}">{img}</a>'

def base_url(handler):
    host = handler.headers.get('X-Forwarded-Host') or handler.headers.get('Host') or 'inbox'
    proto = handler.headers.get('X-Forwarded-Proto') or ('https' if runenv.LAZYCAT else 'http')
    return proto + '://' + host.split(',')[0].strip()

# No confirm()/alert(): the Lazycat client's webview silently suppresses native dialogs.
KEYS_JS = '<script>' + _asset('keys.js') + '</script>'

def keys_page(base, new_id=None):
    e = html.escape
    out = ['<p><a class="sub back" href="/">← 返回</a></p><h3>API key 管理</h3>',
           '<p class="sub">每个 agent 用一个 key。泄露了就“重置”（换新 key，名字不变），不用了就“吊销”。每个 key 下面是一行给 agent 的说明（已含 key），复制给 agent 即可。'
           +
           '完整用法见 <a class="file" href="/api/help">/api/help</a>。</p>']
    keys = ctx.APIKEYS.list()
    for k in keys:
        new = k['id'] == new_id
        out.append(
            f'<div class="key" id="k{k["id"]}"><h4>{e(k["name"])}{" <span class=sub>（刚生成，复制下面的说明给 agent）</span>" if new else ""}</h4>'
            f'<div class="sub">创建于 {fmt(k["created"])} · 最后使用 {fmt(k["last_used"])} · <code>{e(k["key"][:8])}…</code></div>'
            + f'<textarea rows="8" readonly{" autofocus" if new else ""}>{e(agent_line(base, k["key"]))}</textarea>' +
            f'<button class="pri" type="button" onclick="cp(this,0)">复制给 agent 的说明</button>'
            f'<button type="button" onclick="cp(this,1)" data-k="{e(k["key"])}">只复制 key</button>'
            f'<form class="inline two" method="post" action="/keys/reset">'
            f'<input type="hidden" name="id" value="{k["id"]}"><button data-ask="再点一次：换新 key，旧的立刻失效">重置</button></form>'
            f'<form class="inline two" method="post" action="/keys/revoke">'
            f'<input type="hidden" name="id" value="{k["id"]}"><button class="del" data-ask="再点一次：确认吊销">吊销</button></form></div>')
    if not keys:
        out.append('<p class="sub">还没有 key。</p>')
    out.append('<h4 style="margin-top:24px">新建 key</h4><form method="post" action="/keys/create">'
               '<input name="name" maxlength="40" placeholder="名字，比如 Claude Code、日报机器人" required>'
               '<button class="pri">新建</button></form>' + KEYS_JS)
    return page('API key', ''.join(out))

def ping_version(q):
    """A short token that changes when the page the user is looking at has something new."""
    tab = q.get('tab', [''])[0]; cid = q.get('c', [''])[0]
    c = db()
    try:
        d = c.execute('select count(*), coalesce(max(id),0) from drafts where hidden=0').fetchone()
        if tab == 'chat' and cid:
            if tg.is_tg(cid):
                try:
                    ctx.TGS.fetch(cid)            # at most once a minute (cache TTL); nothing runs when no page is open
                except tg.TGError:
                    pass
            m = c.execute('select coalesce(max(id),0) from msgs where chat=?', (cid,)).fetchone()[0]
        else:
            try:
                ctx.TGS.dialogs()
            except tg.TGError:
                pass
            bots_top = c.execute("select coalesce(max(id),0) from msgs where chat like 'tgbot:%'").fetchone()[0]
            m = f"{ctx.TGS._kv(c, 'tg:dialogs_at', 0)}:{c.execute('select coalesce(max(id),0) from tg_sent').fetchone()[0]}:{bots_top}"
        return f'{m}:{d[0]}-{d[1]}'
    finally:
        c.close()

def safe_back(to):
    """Only same-site paths; never an absolute or protocol-relative URL."""
    to = (to or '').strip()
    return to if to.startswith('/') and not to.startswith('//') and '\\' not in to else '/'

def do_refresh(to):
    """The page's refresh button: read again now, then show the same page."""
    to = safe_back(to)
    path, _, qs = to.partition('?')
    if path == '/chat':
        cid = parse_qs(qs).get('c', [''])[0]
        if tg.is_tg(cid):
            start_sync(cid, force=True)    # in the background: the page opens at once and shows what arrives
    else:
        _tg_refresh_bg()
    return to

TG_CHECK = {'running': False, 'at': 0, 'error': ''}

def settings_page():
    st = ctx.TGS.status()
    e = html.escape
    out = ['<p><a class="sub back" href="/">← 返回</a></p><h3>设置</h3>']
    t = ['<div class="sec"><h3>Telegram 账号</h3>']
    state = st['state']
    if st['configured'] and st['has_session'] and state == 'logged_out':
        if not TG_CHECK['running'] and time.time() - TG_CHECK['at'] > 60:
            TG_CHECK['running'] = True; TG_CHECK['at'] = time.time()
            def chk():
                try:
                    ctx.TGS.refresh_state()
                except tg.TGError as ex:
                    TG_CHECK['error'] = ex.msg
                finally:
                    TG_CHECK['running'] = False
            threading.Thread(target=chk, daemon=True).start()
        t.append('<p class="sub">正在确认登录状态…</p>' + RELOAD3_JS)
    elif state == 'ready':
        t.append(f'<p>已登录：<b>{e(st["me"] or "")}</b></p>'
                 '<form class="two" method="post" action="/tg/logout"><button class="del" data-ask="再点一次：退出并让这个登录失效">退出 Telegram</button></form>'
                 '<p class="sub">退出会在 Telegram 服务器上注销这个登录；你也可以在手机 Telegram 的 设置 → 设备 里移除它。</p>')
    elif state == 'qr':
        try:
            svg = tg.qr_svg(st['qr_url'])
        except Exception:
            svg = ''
        t.append('<p><b>用手机扫码登录</b></p><ol><li>打开手机上的 Telegram。</li><li>设置 → 设备 → 链接桌面设备。</li><li>扫描下面的二维码。</li></ol>'
                 f'<div class="qr">{svg}</div><p class="sub">二维码约 30 秒换一次，页面会自动刷新。开了两步验证的话，扫完这里会让你输密码。</p>'
                 '<form method="post" action="/tg/logout"><button>取消</button></form>' + RELOAD3_JS)
        ctx.TGS.poll_login()
    elif state == 'password':
        t.append('<p><b>这个账号开了两步验证</b>，请输入密码：</p><form method="post" action="/tg/password">'
                 '<input type="password" name="pw" autocomplete="off" required><button class="pri">确认</button></form>')
    else:
        if st['configured']:
            t.append('<p>还没有登录。</p><form method="post" action="/tg/login"><button class="pri">用二维码登录</button></form>')
            if TG_CHECK.get('error'):
                t.append(f'<p class="err">{e(TG_CHECK["error"])}</p>')
            if st['error']:
                t.append(f'<p class="err">{e(st["error"])}</p>')
        else:
            t.append('<p class="sub">先填下面三项，保存后就能登录。只想用 Bot 和 agent 对话，可以跳过这里，直接看下面的「和 agent 对话」。</p>')
    cfg_open = '' if st['configured'] else ' open'
    t.append(f'<details{cfg_open} style="margin-top:14px"><summary class="na" style="cursor:pointer">连接设置</summary>'
             '<form method="post" action="/tg/config">'
             f'<label class="sub">api_id（在 my.telegram.org 申请）</label><input name="api_id" inputmode="numeric" value="{e(st["api_id"])}">'
             f'<label class="sub">api_hash {"（已设置，不改就留空）" if st["api_hash_set"] else ""}</label><input name="api_hash" type="password" autocomplete="off">'
             f'<label class="sub">代理（盒子连不上 Telegram 时需要）</label><input name="proxy" placeholder="socks5://地址:端口，多个用逗号隔开，连不上时依次轮换" value="{e(st["proxy"])}">'
             '<button class="pri">保存</button></form></details></div>')
    out.append(''.join(t))
    out.append(bots_settings())
    out.append(allow_settings())
    out.append(proxy_health(st['proxy']))
    return page('设置', ''.join(out) + TWO_JS)

def allow_settings():
    """The allowlist: Telegram chats agents may send to directly, picked from the cached dialogs."""
    from api import BOTFATHER
    e = html.escape
    allow = ctx.TGS.allowed()
    c = db()
    try:
        dialogs = c.execute("select chat, name, kind from tg_dialogs where chat != 'tg:me' order by last_ts desc").fetchall()
    finally:
        c.close()
    names = {d[0]: d[1] for d in dialogs}
    kinds = {'u': '私聊', 'g': '群', 'c': '频道'}
    out = ['<div class="sec" id="allow"><h3>直接发送白名单</h3>',
           '<p class="sub">名单里的 Telegram 会话，agent 用 /api/send 发消息会直接发出，不再进草稿等你确认。其余会话照旧要确认。</p>']
    if allow:
        out.append('<ul>')
        for ch in allow:
            out.append(f'<li><b>{e(names.get(ch) or ch)}</b> <span class="sub">{e(ch)}</span> '
                       f'<form class="inline" method="post" action="/tg/allow" style="display:inline"><input type="hidden" name="del" value="{e(ch)}">'
                       '<button class="del">移除</button></form></li>')
        out.append('</ul>')
    else:
        out.append('<p>名单是空的。</p>')
    opts = ''.join(f'<option value="{e(d[0])}">{e(d[1] or d[0])}（{kinds.get(d[2], d[2] or "")}）</option>'
                   for d in dialogs if d[0] not in allow and d[0] != BOTFATHER)
    if opts:
        out.append('<form method="post" action="/tg/allow"><select name="add">' + opts + '</select>'
                   '<button class="pri" data-ask="再点一次：以后 agent 可以不经确认直接给它发消息">加入白名单</button></form>')
    else:
        out.append('<p class="sub">没有可加的会话（先登录 Telegram，会话列表同步后会出现在这里）。</p>')
    out.append('</div>')
    return ''.join(out)


def proxy_health(current):
    """Store edition: only the state of the proxies the user typed in (there is no built-in proxy)."""
    e = html.escape
    hs = tgbot.health(current)
    if not any(h['proxy'] != '直连' for h in hs):
        return ''
    word = {'ok': '可用', 'bad': '不可用', 'unknown': '未用过'}
    items = []
    for i, h in enumerate(hs, 1):
        extra = f'，{h["ms"]} ms' if h['state'] == 'ok' and h['ms'] is not None else ''
        if h['state'] == 'bad':
            extra = f'，{e(h["err"])}，{h["retry_in"]} 秒后重试'
        items.append(f'<li>{i}. <code>{e(h["proxy"])}</code> · {word[h["state"]]}{extra}</li>')
    return ('<div class="sec" id="proxy"><h3>代理状态</h3><p class="sub">按顺序优先使用，不可用的先跳过，后台每 15 秒检查一次，恢复后自动用回。'
            '地址在上面「Telegram 账号 → 连接设置」里修改。</p><ul class="sub">' + ''.join(items) + '</ul></div>')


def bot_token_settings(sm):
    """Store edition: bring your own bot (token from @BotFather) and bind a group with /bind <code>."""
    e = html.escape
    out = ['<details style="margin-top:12px"' + (' open' if sm['bot'] is not None or not ctx.TGS.configured() else '') + '>'
           '<summary class="na" style="cursor:pointer">用自己的 Bot token（不登录 Telegram 账号也能用）</summary>']
    if sm['bot'] is not None:
        code = ctx.BOTS.bind_code()
        out.append(f'<p>已保存 bot <b>@{e(sm["bot"])}</b>。还差一步，把它绑定到你的话题群：</p><ol>'
                   '<li>在 Telegram 里新建一个群（只有你自己即可），在群设置里打开<b>话题</b>（Topics）。</li>'
                   f'<li>把 @{e(sm["bot"])} 加进群，设为管理员，勾选<b>管理话题</b>。</li>'
                   f'<li>在群里发送：<code>/bind@{e(sm["bot"])} {e(code)}</code></li></ol>'
                   '<p class="sub">发送这条命令的人会被记为本人：之后 bot 只保存你在话题里说的话。这一页会自动刷新。</p>' + RELOAD5_JS)
    out.append('<form method="post" action="/bots/token"><label class="sub">Bot token（在 @BotFather 里 /newbot 取得）</label>'
               '<input name="token" type="password" autocomplete="off" placeholder="123456789:AA…" required>'
               '<button class="pri">保存</button></form></details>')
    return ''.join(out)

RELOAD5_JS = '<script>setTimeout(function(){if(!window.__leaving&&!document.querySelector("input[name=token]").value)location.reload()},5000)</script>'

def bots_settings():
    if not ctx.BOTS:
        return ''
    e = html.escape
    sm = ctx.BOTS.summary()
    out = ['<div class="sec" id="bots"><h3>和 agent 对话</h3>',
           '<p class="sub">一个 bot 加一个只有你和它的群：agent 每个任务开一个话题，在里面和你对话，消息推到你手机上。'
           '只认你一个人；话题闲置后自动关闭，不会删除任何东西。bot 和群可以用你的 Telegram 账号自动建立，也可以用你自己的 Bot token。</p>']
    if sm['ready']:
        out.append(f'<p>已建好 · bot @{e(sm["bot"])} · {sm["open"]} 个话题进行中，{sm["closed"]} 个已结束</p>'
                   '<p class="sub">如果你在 Telegram 里删了这个 bot 或群，应用会在几分钟内发现；也可以点“重新检查”立刻确认，删掉的会重新建。</p>'
                   '<form method="post" action="/bots/setup"><button>重新检查</button></form>')
    else:
        if sm['setup']:
            out.append('<p>正在建立…</p>' + RELOAD3_JS)
        else:
            what = '建一个群（bot 已经有了：@' + e(sm['bot']) + '）' if sm['bot'] else '建一个 bot 和一个群'
            out.append(f'<form class="two" method="post" action="/bots/setup"><button class="pri" data-ask="再点一次：用你的 Telegram 账号{what}">建立</button></form>')
    if not sm['ready']:
        out.append(bot_token_settings(sm))
    if sm['note'] and sm['note'] != '已建好':      # "已建好" is said by the line above; when not ready it is stale
        out.append(f'<p class="sub">进度：{e(sm["note"])}</p>')
    out.append('<form method="post" action="/bots/config" style="margin-top:12px">'
               f'<label class="sub">话题闲置多久自动关闭（小时）</label><input name="idle_hours" inputmode="numeric" value="{sm["idle_hours"]}">'
               '<button>保存</button></form></div>')
    return ''.join(out)
