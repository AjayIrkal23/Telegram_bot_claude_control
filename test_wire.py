"""The real python-telegram-bot application with a fake network: the handlers as main() sets them up, and what really goes
to Telegram (button styles and copy buttons of a newer Bot API through the old library, link previews off, the menu)."""
import asyncio
import json

from telegram import Update
from telegram.ext import Application
from telegram.request import BaseRequest

import bot
import face_guard
import panel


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


def tapped(app, data: str, message_id: int) -> Update:
    message = {"message_id": message_id, "date": 1, "chat": CHAT, "text": "x"}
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
        await app.post_init(app)
        assert [c["command"] for c in net.calls("setMyCommands")[0]["commands"]] == ["start", "projects", "sessions", "guard"]

        await app.process_update(typed(app, "/start", 50))
        removal, first = net.calls("sendMessage")[:2]
        assert removal["reply_markup"] == {"remove_keyboard": True} or json.loads(removal["reply_markup"]) == {"remove_keyboard": True}
        assert first["parse_mode"] == "HTML" and "Which PC?" in first["text"] and first["chat_id"] == 1
        assert {"is_disabled": True} in (first["link_preview_options"], json.loads(json.dumps(first["link_preview_options"])))
        assert 50 in [c["message_id"] for c in net.calls("deleteMessage")]
        panel_id = net.calls("editMessageText")[-1]["message_id"]
        assert [k.get("style") for k in keys(net.calls("editMessageText")[-1])] == ["primary", "primary", None]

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
        assert not [c for c in net.asked if c[0] not in ("getMe", "setMyCommands", "sendMessage", "editMessageText",
                                                          "deleteMessage", "answerCallbackQuery")]
        await app.shutdown()

    asyncio.run(run())
