# R2: the chat side of the virtual PC (Bot API and python-telegram-bot)

Checked on 23 December 2026. **Proven** = run offline on mercy. **Read** = official page or source code. **Mine** = my conclusion.

## 1. Answer

- Bot API is at **10.5** (22 Nov 2026). The newest python-telegram-bot (PTB) is **22.8** (12 Jun 2026) and covers Bot API **10.0** only.
- **HTML widgets cannot be used.** They would have been a live dashboard inside a message. The documentation still says they work in the
  private chat, but Telegram's server refuses them for ordinary bots since 13 November, and the maintainer repeated this on 10 December.
- Mine: keep polling and the two-card flow. Open the Mini App from the menu button and from an inline button on each card. Use the chat for
  status cards, one-tap actions, confirmations, command output and files. Mouse, keyboard and live screen belong in the Mini App only.
- Upgrading to PTB 22.8 is low risk. Methods newer than 10.0 work through `do_api_request`; proven offline even on the installed 21.11.1.

## 2. Facts that decide

| Fact | Source, date |
|---|---|
| 9.4 (9 Feb): button colours, custom emoji icons, bots create private-chat topics. 9.5 (1 Mar): `date_time`, drafts for all bots. 10.1 (11 Jun): rich messages. 10.3 (24 Aug): buttons in rich messages, disabled buttons, Stop button on drafts. 10.4 (9 Nov): widgets. 10.5 (22 Nov): `setMySettings`, topic sidebar | [changelog](https://core.telegram.org/bots/api-changelog), read |
| "General bots aren't allowed to use widgets even in private chats" (13 Nov); "Widgets still can't be used in production" (10 Dec). Error: `INPUT_MEDIA_WIDGET_NOT_ALLOWED` | [tdlib/telegram-bot-api #947](https://github.com/tdlib/telegram-bot-api/issues/947), contributor levlam; contradicts the [widgets page](https://core.telegram.org/bots/widgets#availability) |
| PTB 22.8 needs Python ≥3.10 and supports Bot API 10.0. Full 10.5 support is still open work; milestone v23 is due 25 Dec | [PyPI](https://pypi.org/project/python-telegram-bot/), [#5425](https://github.com/python-telegram-bot/python-telegram-bot/pull/5425), [v23](https://github.com/python-telegram-bot/python-telegram-bot/milestone/53) |
| Sending: about 1 message per second in one chat (short bursts allowed, then 429), about 30 per second in total. No official limit for edits or drafts | [FAQ](https://core.telegram.org/bots/faq), read |
| Cloud Bot API: download ≤20 MB, upload ≤50 MB, photo ≤10 MB (width + height ≤10000, ratio ≤20). Local server: upload 2000 MB, download unlimited | [getFile](https://core.telegram.org/bots/api#getfile), [sendDocument](https://core.telegram.org/bots/api#senddocument), [local server](https://core.telegram.org/bots/api#using-a-local-bot-api-server), read |
| Telegram Desktop: bot threads 6.2.0, button colours 6.5.0, rich messages 6.9.0, buttons in them 7.1.0. Newest is 7.5.4 (22 Dec) | [releases](https://github.com/telegramdesktop/tdesktop/releases), read |

## 3. Recommended way, with exact calls

`OWNER` is his user id, which is also the private chat id. `URL` is `https://pc.docketrun.in`.

**Opening the Mini App** (menu button for his chat only, and one button on each PC card):

```python
await bot.set_chat_menu_button(chat_id=OWNER, menu_button=MenuButtonWebApp("Virtual PC", WebAppInfo(URL)))
InlineKeyboardButton(f"Open {pc.name}", web_app=WebAppInfo(f"{URL}/?pc={pc.name}"))
await bot.set_my_commands([BotCommand("start", "Choose the PC"), BotCommand("status", "CPU, memory, network"),
                           BotCommand("run", "Run a command")], scope=BotCommandScopeChat(OWNER))  # at most 100
```

Never open it from a reply-keyboard `web_app` button or from inline mode: `initData` is then empty, so the PC cannot know who is calling.
A reply-keyboard Mini App can only send up to 4096 bytes back to the chat with `sendData`. Mine: leave inline mode off altogether, because
its queries come from any chat and a result could put PC data into another chat.

**Status card that updates itself** (edit one message; stop by itself after 2 minutes; offer a Stop button):

```python
async def live(msg, render, kb, stop: asyncio.Event):   # render() -> HTML text; run with asyncio.create_task
    end, shown = time.monotonic() + 120, ""
    while time.monotonic() < end and not stop.is_set():
        text = await render()
        if text != shown:
            try:
                await msg.edit_text(text, parse_mode="HTML", reply_markup=kb)   # without kb the buttons vanish
                shown = text
            except RetryAfter as e:
                wait = e.retry_after                                            # int, or timedelta in 22.x
                await asyncio.sleep(getattr(wait, "total_seconds", lambda: wait)())
            except BadRequest as e:
                if "not modified" not in str(e).lower():
                    raise
        await asyncio.sleep(3)
```

**Output of a long command** as a draft (private chat only, a 30-second preview, no buttons under it), then saved as a real message:

```python
await bot.do_api_request("sendMessageDraft", api_kwargs={"chat_id": OWNER, "draft_id": run_id,   # non-zero int
    "text": f"<pre>{html.escape(tail[-3500:])}</pre>", "parse_mode": "HTML", "can_stop": True})
# repeat every 1-3 s while there is output, and at least every 25 s; then:
await bot.send_message(OWNER, f"<pre>{html.escape(tail[-3500:])}</pre>", parse_mode="HTML")       # more: send a file

async def on_stop(update, ctx):                  # PTB <= 22.8 does not know this update
    s = update.api_kwargs.get("stopped_message_generation")
    if s and s["chat"]["id"] in ALLOWED:
        STOP[int(s["draft_id"])].set()
app.add_handler(TypeHandler(Update, on_stop), group=1)
```

**Buttons and confirmations.** Styles are `danger` (red), `success` (green), `primary` (blue); `callback_data` is ≤64 bytes.

```python
InlineKeyboardButton("Restart mercy", callback_data="pw:0:restart", style="danger")              # 22.x
InlineKeyboardButton("Keep", callback_data="keep:1", api_kwargs={"style": "success"})            # also 21.11.1
InlineKeyboardButton("Restarting...", api_kwargs={"disabled": {}})                              # no callback_data
await query.answer("Sent to mercy", show_alert=True)                                            # ≤200 characters
```

Reply-keyboard buttons take the same `style`, and `force_reply=True` on a keyboard (10.3, via `api_kwargs`) opens the reply box, for example
to ask for a folder name. Mine: for the PIN use a 3x4 inline keypad (`pin:<nonce>:<digit>`) and show only dots, so the PIN never becomes a
chat message. The PC that acts checks the PIN and the pending action.

**Files.** The bot ignores files today, so add a handler:

```python
app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & filters.Document.ALL, on_file))
doc = update.effective_message.document                  # call allowed(update) first
if (doc.file_size or 0) > 20 * 1024 * 1024: ...          # say: too big for Telegram, use the Mini App
name = Path(doc.file_name or "").name.lstrip(".") or doc.file_unique_id      # untrusted name; never overwrite
await (await doc.get_file()).download_to_drive(folder / name)

with path.open("rb") as fh:                              # PC -> phone, ≤50 MB
    await bot.send_document(OWNER, fh, filename=path.name, disable_notification=True, write_timeout=300)
```

A picture sent as a photo arrives in `message.photo`, not in `document`; handle `filters.PHOTO` too or ask him to send it as a file.

**Small helpers.**

```python
InlineKeyboardButton("Copy IP", copy_text=CopyTextButton(ip))        # 1-256 characters
f'<tg-time unix="{int(ts)}" format="r">{fallback}</tg-time>'         # r = relative time; or wDT; HTML mode
await message.set_reaction("\U0001F440")                             # eyes = received
await message.set_reaction("\U0001F44C")                             # OK hand = done; a check mark is not in the list
await card.pin(disable_notification=True)                            # any normal message in a private chat
send_message(..., disable_notification=True, protect_content=True)   # silent; no forwarding or saving
```

**Rich messages** give real tables and folding parts (≤32768 characters, 500 blocks, 20 columns, 16 levels):

```python
rich = {"html": "<h3>mercy</h3><table bordered compact><tr><td>CPU</td><td>12%</td></tr></table>"
                "<details><summary>Processes</summary><pre>...</pre></details>"}
await bot.do_api_request("sendRichMessage", api_kwargs={"chat_id": OWNER, "rich_message": rich, "reply_markup": kb})
await bot.do_api_request("editMessageText", api_kwargs={"chat_id": OWNER, "message_id": mid,
                                                        "rich_message": rich, "reply_markup": kb})
```

PTB prints a warning for the second call (proven); the request is correct. Escape `<`, `>` and `&` in all values.

**Topics, one per PC (optional; mine: not in version 1).** Turn on "Threaded Mode" in the BotFather Mini App, or:

```python
await bot.do_api_request("setMySettings", api_kwargs={"has_topics_enabled": True,
    "allows_users_to_create_topics": False, "has_topic_sidebar": True})
topic = await bot.create_forum_topic(chat_id=OWNER, name="mercy")           # keep the id on BOTH PCs
await bot.send_message(OWNER, "...", message_thread_id=topic.message_thread_id)
```

`reply_*` stays in the topic by itself (21.11.1 and 22.8 source). Direct `send_*` calls need `message_thread_id`.

**Keep long polling.** A webhook stops `getUpdates`, which breaks the mercy/girni takeover, and needs public HTTPS on port 443, 80, 88 or
8443. Leave `allowed_updates` unset; `[]` restores the default if an older setting narrowed it. Never pass `Update.ALL_TYPES`.

## 4. What works on which PC

All of this is Telegram-side. mercy's bot serves both PCs (girni through ssh); girni's own bot serves girni when mercy is silent.

| Feature | mercy | girni | PTB 21.11.1 / 22.8 | Remark |
|---|---|---|---|---|
| Menu button, inline `web_app` button, commands | yes | yes | native / native | one set for the whole bot |
| Live status card by edits | yes | yes | native / native | girni: one ssh call per refresh |
| Command output as draft | yes | needs streaming in `agent.py` | raw / draft native, `can_stop` in `api_kwargs` | private chat only |
| Rich messages | yes | yes | raw / raw | updated apps |
| Button colours, copy button | yes | yes | colours via `api_kwargs` / native | updated apps |
| File to the PC ≤20 MB | yes | lands on mercy, then copy to girni | native / native | |
| File from the PC ≤50 MB | yes | fetch to mercy, then send | native / native | |
| Silent, pin, reaction, date-time | yes | yes | native (`tg-time` is plain HTML) / native | |
| Topics | yes | yes, with shared ids | create native, settings raw | |
| Widgets, checklists | no | no | none | refused; business accounts only |

## 5. python-telegram-bot 21.11.1 to 22.8

- Change `requirements.txt` to `python-telegram-bot==22.8` and update both venvs. mercy has Python 3.12, girni 3.10.12; both qualify.
  `httpx` 0.28.1 on mercy is inside the required `>=0.27,<0.29`.
- Removed or changed since 21.11.1 ([changelog](https://docs.python-telegram-bot.org/en/stable/changelog.html)): `filters.CHAT`,
  `Defaults.quote` and `.disable_web_page_preview`, `proxy_url`, timeout arguments of `run_polling`, `quote=` of `reply_*` (now
  `do_quote`), argument order in `send_gift`, `ReplyParameters` and `UniqueGift`, Python 3.9. `RetryAfter.retry_after` as int is deprecated.
- Read (grep): the bot uses none of the removed things. Its `disable_web_page_preview=True` still works in 22.8.
- Not done: the tests were not run against 22.8 (no installs). Run `test_core.py` and `test_pcs.py` in a fresh venv before switching.
- Pin the version. v23 changes the Telegram types to dataclasses (breaking) and may appear within days.

## 6. Traps

1. Widgets: the docs say yes, the server says no. Do not build on them.
2. `lead.py` calls `app.initialize()` and `app.start()`, so PTB never calls `post_init` (read in PTB source). Put the menu button and
   command setup in `lead.run`, after `initialize`.
3. `lead.py`: girni starts listening once mercy's last heartbeat is 35 s old. If a network change on mercy cuts the heartbeat but not
   Telegram, girni polls too from about 25 to 35 s after the change, and a "Confirm within 60 s" tap can reach girni, which cannot reach
   mercy. The change then reverts although he confirmed. Raise `SILENT` well above the window (say 90 s), or confirm through the Mini App.
   (Mine, from the code.)
4. A URL parameter such as `?pc=` is not signed. The PC must check the signed user itself and treat `?pc=` as a hint.
5. An update type PTB does not know has no `effective_user` and no `effective_chat` (proven), so `allowed()` cannot be used on it.
6. An edit with the same text raises "message is not modified"; an edit without `reply_markup` removes the keyboard.
7. Private-chat topics broke in production on 9-10 November ("message thread not found",
   [#905](https://github.com/tdlib/telegram-bot-api/issues/905)), and apps keep old topic names until updated
   ([#915](https://github.com/tdlib/telegram-bot-api/issues/915)). Fall back to the main chat.
8. A local Bot API server needs `api_id` and `api_hash` and `logOut` from the cloud (no return for 10 minutes). girni's standby bot and the
   Face Guard daemon use the same token on the cloud server, so they would stop working. Do not set it up.
9. The send limit is shared by everything that uses the token, including Face Guard alerts.
10. Chats with a bot are not end-to-end encrypted. A screenshot or a password in the chat stays on Telegram's servers and on every logged-in
    device. Bots can delete messages in this chat only within 48 hours.

## 7. Not possible

- Mouse, keyboard and continuous screen inside the chat. A chat has buttons, text and media; this has to be the Mini App.
- A dashboard inside a message that draws itself (widgets are off). Editing the message or the Mini App are the replacements.
- Checklists from a normal bot (`sendChecklist` needs a business connection). A rich list with checkboxes can only display state.
- Files over 20 MB in or 50 MB out through the cloud Bot API.
- Button colours other than the three.
- Relying on his reactions as commands: the docs deliver them only to administrator bots (private chats not tested).
- Custom emoji as button icons unless the bot owner has Telegram Premium (or a bought username). Nothing here needs it.

## 8. Must be installed

| What | Where | Why |
|---|---|---|
| `python-telegram-bot==22.8` | bot venv on mercy and girni | native colours and drafts; optional for raw calls |

Nothing else for the chat side, and nothing costs money. No Telegram Desktop was found on mercy (snap, flatpak, dpkg, process list), so a
desktop test there needs Telegram Web in a browser or a Desktop install.

## 9. What the other parts must know

- Mini App: validate `initData` on the PC: HMAC-SHA-256 of the sorted fields with key HMAC-SHA-256(bot token, key "WebAppData"), then check
  `auth_date` and the user id ([webapps](https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app)).
- Mini App methods work only on the original domain since 20 July 2026. Serve everything from one origin.
- Telegram Web [A](https://github.com/Ajaxy/telegram-tt/blob/master/src/util/browser/iframe.ts) and
  [K](https://github.com/morethanwords/tweb/blob/master/src/components/webApp.tsx) run it in a sandboxed iframe with `allow-pointer-lock` and
  `clipboard-write`, but without `clipboard-read`. `readTextFromClipboard` works only from the attachment menu, which ordinary bots lack.
  Mine: take pasted text from the browser's `paste` event.
- Telegram Desktop uses the system webview (my knowledge). Pointer lock, browser shortcuts and fullscreen (`requestFullscreen`, 8.0) were
  not checked there or in the web clients.
- PC agent: `agent.py` answers one JSON request and `pcs.py` waits 20 s by default. Long commands and file copies to girni need another path.
- Standby: topic ids and any chat settings must exist on girni too.

## 10. Open points

- Not checked on his phone: which app version draws rich messages, colours and the draft Stop button.
- Edit and draft rate limits are unpublished. Measure with the real bot and always honour `retry_after`.
- Not tested with a real bot (no messages were sent): drafts disappearing after 30 s, rich messages, what a threaded chat does with a
  message that has no thread id, and ephemeral replies (10.4: a reply only the tapper sees, may vanish, delivery not guaranteed).
- Widgets may return; the maintainer gives no date. Recheck issue #947 before anyone plans with them.
- Owner decisions: threaded topics per PC (changes how the chat looks), and whether screenshots and secrets may appear in the chat at all.
