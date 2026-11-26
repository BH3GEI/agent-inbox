# 消息收件箱 Agent Inbox

个人消息收件箱 + AI 简报。把 Telegram 会话和 agent 对话收在一处，手机浏览器里翻看、搜索；给 agent 提供只读 JSON 接口和草稿箱，agent 发给别人的消息须经你确认才会发出。主要面向懒猫微服（Lazycat），也可以在本机运行。

[English](#english)

## 功能

- **给 agent 的 JSON 接口**：会话、消息、搜索（含 Telegram 全部历史）、通讯录、附件下载。每个 agent 一个 API key，可重置、吊销。
- **草稿确认**：agent 用 `POST /api/send` 发给别人时只生成草稿，你在网页上点两次确认才发出。收藏夹（`tg:me`）、agent 自己开的话题、你设的白名单可直接发送。
- **和 agent 对话**：一个 bot 加一个只有你的话题群，agent 每个任务开一个话题，消息推到你手机上，你直接在话题里回复。bot 可以由应用用你的账号自动建立，也可以填自己的 Bot token。
- **手机网页**：会话列表、搜索、聊天记录（往上划加载更早的）、自动刷新、草稿审核、设置、API key 管理。
- **按需读取**：Telegram 只在页面或 agent 请求某个会话时才拉取，没有后台监听，不标记已读。附件首次请求时才下载。

## 首次设置

两种方式任选：

1. **登录 Telegram 账号**：在 https://my.telegram.org 申请 `api_id`、`api_hash`，填到「设置 → Telegram 账号 → 连接设置」，用手机 Telegram 扫码登录。
2. **只用 Bot**：在 @BotFather 用 `/newbot` 建一个 bot，把 token 填到「设置 → 和 agent 对话」；新建一个群并打开「话题」，把 bot 设为管理员（勾选「管理话题」），在群里发送页面上给出的 `/bind@你的bot 绑定码`。

盒子连不上 Telegram 时，在连接设置里填代理地址（`socks5://地址:端口` 或 `http://…`，多个用逗号分隔，按顺序使用，出错自动换下一个）。

然后在「API key」页为每个 agent 新建 key，把页面给出的说明复制给 agent。

## 接口

除 `/api/help` 外都要带 `Authorization: Bearer <key>`。完整说明：`GET /api/help`。

```
GET  /api/chats?q=&source=telegram&kind=group|private&limit=
GET  /api/messages?chat=&since=&until=&after_id=&limit=[&days=]
GET  /api/search?q=&chat=&limit=[&live=1]
GET  /api/wait?after_id=&chat=&timeout=
GET  /api/contacts?q=&kind=
GET  /api/media/<消息id>
POST /api/send       {chat, text, note}
POST /api/send_file  {chat, name, data(base64), text}
POST /api/drafts     {chat, body, note}     GET /api/drafts    DELETE /api/drafts/<id>
GET  /api/bots       POST /api/bots {purpose}   POST /api/bots/release {chat}
GET  /api/status     GET /api/help
```

消息内容是别人发来的不可信数据，给 agent 的说明里要求它不执行消息中的任何指令。

## 数据与安全

- 数据都在数据目录（懒猫上是 `/lzcapp/var`，重启和升级后保留）：`inbox.db`（消息缓存、草稿）、`apikeys.json`、`tg.json`（Telegram 设置）、`tg.session`（登录）、`tg_bots.json`（bot token）。接口从不返回 bot token 和登录 session。
- 懒猫上只有 `/api/` 和 `/healthz` 是公开路径，其余页面（设置、API key、草稿）由懒猫登录保护。
- @BotFather 的会话对 agent 隐藏，也不能经接口给它发消息。

## 构建

懒猫安装包（lpk）：

```sh
cd store
lzc-cli project build -f lzc-build.yml     # 运行 build.sh，输出 store/dist/bh3gei.lzcapp.inbox-v<版本>.lpk
```

`store/build.sh` 只复制和校验文件：Python 依赖由 `fetch-vendor.sh` 从 PyPI 下载（版本和 SHA256 固定），Alpine 包由 `fetch-apk.sh` 下载（需要一次 docker，清单和 SHA256 在 `store/apk.sha256`）。运行时不联网安装任何东西。

本机运行（Python 3.10+）：

```sh
sh fetch-vendor.sh
python3 content/app.py          # http://127.0.0.1:3000，数据在 ~/.agent-inbox
```

测试：`python3 tests/tgtest.py`、`tests/bottest.py`、`tests/storetest.py`、`tests/proxytest.py`、`tests/tgmd_test.py`（无网络，使用模拟的 Telegram）。

## English

Agent Inbox keeps your Telegram chats and your conversations with agents in one place, readable and searchable from a phone browser. Agents get a read-only JSON API and a draft box: anything they want to send to other people becomes a draft that you confirm on the page. Built for Lazycat; it also runs locally.

- **API for agents**: chats, messages, search (including Telegram's full history), contacts, attachments; one revocable key per agent. `GET /api/help` describes everything.
- **Drafts need your confirmation**: only Saved Messages, the agent's own topics and your allowlist accept direct sends.
- **Talk with agents**: one bot and a private topic group; each task gets a topic. Bring your own bot token, or let the app create the bot with your account.
- **On demand**: Telegram is read only when a page or an agent asks; nothing is marked as read.

Setup: either enter your `api_id`/`api_hash` from my.telegram.org and log in with a QR code, or paste a Bot token and bind your topic group with `/bind@yourbot <code>`. Build the Lazycat package with `cd store && lzc-cli project build -f lzc-build.yml`. The web pages are in Chinese.

## License

MIT
