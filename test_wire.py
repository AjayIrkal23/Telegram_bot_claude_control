"""The real python-telegram-bot application with a fake network: the handlers as main() sets them up, and what really goes
to Telegram (button styles and copy buttons of a newer Bot API through the old library, link previews off, the menu)."""
import asyncio
import json

from telegram import Update
from telegram.ext import Application
from telegram.request import BaseRequest

import agent
import bot
import face_guard
import panel
from fakeassist import MERCY, assist_on


class FakeTelegram(BaseRequest):
    """Answers like api.telegram.org and keeps what was asked."""

    def __init__(self):
        self.asked, self.message_id = [], 100

    @property
    def read_timeout(self):
        return 5.0

    async def initialize(self):
        pass

    async def shutdown(self):
        pass

    async def do_request(self, url, method, request_data=None, *args, **kwargs):
        endpoint = url.rsplit("/", 1)[1]
        sent = {k: v for k, v in (request_data.parameters if request_data else {}).items()}
        self.asked.append((endpoint, sent))
        result: object = True
        if endpoint == "getMe":
            result = {"id": 9, "is_bot": True, "first_name": "PC bot", "username": "pcbot"}
        elif endpoint == "getChatMenuButton":
            result = {"type": "default"}
        elif endpoint in ("sendMessage", "editMessageText"):
            self.message_id += endpoint == "sendMessage"
            result = {"message_id": sent.get("message_id", self.message_id), "date": 0, "chat": {"id": 1, "type": "private"}, "text": "x"}
        return 200, json.dumps({"ok": True, "result": result}).encode()

    def calls(self, endpoint: str) -> list[dict]:
        return [sent for name, sent in self.asked if name == endpoint]


HIM = {"id": 1, "is_bot": False, "first_name": "owner"}
CHAT = {"id": 1, "type": "private"}


def typed(app, text: str, message_id: int) -> Update:
    entities = [{"type": "bot_command", "offset": 0, "length": len(text)}] if text.startswith("/") else []
    return Update.de_json({"update_id": message_id, "message": {"message_id": message_id, "date": 0, "chat": CHAT, "from": HIM,
                                                               "text": text, "entities": entities}}, app.bot)


def tapped(app, data: str, message_id: int, date: int = 1) -> Update:
    """date=0: a message of some days ago."""
    message = {"message_id": message_id, "date": date, "chat": CHAT, "text": "x"}
    return Update.de_json({"update_id": 1000 + message_id, "callback_query": {
        "id": data, "from": HIM, "chat_instance": "c", "data": data, "message": message}}, app.bot)


def keys(sent: dict) -> list[dict]:
    markup = sent["reply_markup"]
    markup = json.loads(markup) if isinstance(markup, str) else markup
    return [button for row in markup.get("inline_keyboard", []) for button in row]


def test_the_bot_over_the_wire(two, monkeypatch):
    seen = []

    async def daemon(method, path):
        seen.append(path)
        return {"state": "locked", "camera": {"status": "ok"}}

    monkeypatch.setattr(face_guard, "call", daemon)
    two[0].answers |= {"github_login": {"code": "AB12-CD34", "screen": ""}, "github_result": {"state": "ok", "user": "octo"}}

    async def run():
        net = FakeTelegram()
        app = bot.build(Application.builder().token("1:x").request(net).get_updates_request(FakeTelegram()))
        await app.initialize()
        await bot.on_listen(app, True)
        assert [c["command"] for c in net.calls("setMyCommands")[0]["commands"]] == ["start", "projects", "sessions", "guard", "status"]
        reset, = net.calls("setChatMenuButton")        # no PC has the app: the menu button is the "/" menu again
        assert "COMMANDS" in str(reset["menu_button"])

        await app.process_update(typed(app, "/start", 50))
        removal, first = net.calls("sendMessage")[:2]
        assert removal["reply_markup"] == {"remove_keyboard": True} or json.loads(removal["reply_markup"]) == {"remove_keyboard": True}
        assert first["parse_mode"] == "HTML" and "Your PCs" in first["text"] and first["chat_id"] == 1
        assert {"is_disabled": True} in (first["link_preview_options"], json.loads(json.dumps(first["link_preview_options"])))
        assert 50 in [c["message_id"] for c in net.calls("deleteMessage")]
        panel_id = net.calls("editMessageText")[-1]["message_id"]
        assert [k.get("style") for k in keys(net.calls("editMessageText")[-1])] == ["primary", "primary", None, None]

        await app.process_update(tapped(app, "m:mercy", panel_id))
        assert "● <b>mercy</b>" in net.calls("editMessageText")[-1]["text"]
        assert {"callback_query_id": "m:mercy"}.items() <= net.calls("answerCallbackQuery")[-1].items()

        await app.process_update(tapped(app, "gl:mercy", panel_id))
        await asyncio.gather(*panel.TASKS)
        code_page = next(c for c in net.calls("editMessageText") if "AB12-CD34" in c["text"])
        assert keys(code_page)[0] == {"text": "Copy code", "copy_text": {"text": "AB12-CD34"}, "style": "primary"}

        await app.process_update(tapped(app, "fg:status", panel_id))     # the guard's handler, not the router
        assert seen == ["/api/status"] and "That button is from before" not in str(net.calls("answerCallbackQuery"))

        await app.process_update(typed(app, "nothing", 200))
        assert 200 in [c["message_id"] for c in net.calls("deleteMessage")]
        assert not [c for c in net.asked if c[0] not in ("getMe", "setMyCommands", "setChatMenuButton", "sendMessage", "editMessageText",
                                                          "deleteMessage", "answerCallbackQuery")]
        await app.shutdown()

    asyncio.run(run())


def test_docketrun_assist_over_the_wire(two):
    assist_on(two[0], MERCY)
    agent.AGENT_JSON.write_text(json.dumps({"host": MERCY}))

    async def run():
        net = FakeTelegram()
        app = bot.build(Application.builder().token("1:x").request(net).get_updates_request(FakeTelegram()))
        await app.initialize()
        await bot.on_listen(app, True)
        assert [c["command"] for c in net.calls("setMyCommands")[0]["commands"]] == ["start", "projects", "sessions", "guard", "status", "lock"]
        menu, = net.calls("setChatMenuButton")
        button = menu["menu_button"] if isinstance(menu["menu_button"], dict) else json.loads(menu["menu_button"])
        assert menu["chat_id"] == 1 and button == {"type": "web_app", "text": "Assist", "web_app": {"url": f"https://{MERCY}/tg/?pc=mercy"}}

        await app.process_update(typed(app, "/status", 60))
        assert any("<b>mercy</b> on" in sent["text"] for sent in net.calls("sendMessage"))      # the panel, anew at the bottom
        panel_id = net.message_id
        await app.process_update(tapped(app, "m:mercy", panel_id))
        opens = [k for k in keys(net.calls("editMessageText")[-1]) if "web_app" in k]
        assert opens[0] == {"text": "Open mercy", "web_app": {"url": f"https://{MERCY}/tg/?pc=mercy"}, "style": "success"}

        await app.process_update(tapped(app, "vpc:lock:mercy", panel_id))     # under a message of vpc-root, not a page
        assert net.calls("answerCallbackQuery")[-1]["text"].startswith("Locked: mercy")
        await app.process_update(typed(app, "/lock", 61))
        assert [cmd for cmd, _ in two[0].asked].count("lock_all") == 2
        await asyncio.gather(*panel.TASKS)
        await app.shutdown()

    asyncio.run(run())


def test_buttons_of_some_days_ago_over_the_wire(two):
    """Of such a message Telegram gives no more than the number. A library that then refuses to edit it would leave "phone is connected" with
    its Remove, and an old panel without an answer."""
    assist_on(two[0], MERCY)

    async def run():
        net = FakeTelegram()
        app = bot.build(Application.builder().token("1:x").request(net).get_updates_request(FakeTelegram()))
        await app.initialize()
        await app.process_update(tapped(app, "vpc:remove:mercy:" + "a" * 16, 70, date=0))
        changed, = net.calls("editMessageText")
        assert changed["message_id"] == 70 and "Removed." in changed["text"] and [k["text"] for k in keys(changed)] == ["OK"]
        assert [c["text"] for c in net.calls("answerCallbackQuery")] == ["Removed."]

        await app.process_update(tapped(app, "m:mercy", 71, date=0))                # an old panel is still one
        assert net.calls("editMessageText")[-1]["message_id"] == 71 and "● <b>mercy</b>" in net.calls("editMessageText")[-1]["text"]
        assert "Something went wrong" not in str(net.asked)
        await asyncio.gather(*panel.TASKS)
        await app.shutdown()

    asyncio.run(run())
