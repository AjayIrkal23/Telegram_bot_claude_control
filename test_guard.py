"""Face Guard: the page in the panel, the fg:* buttons of the daemon's own alerts, and the client (fake daemon, no network)."""
import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup
from telegram.error import BadRequest

import face_guard
import ui
from fakechat import INFO, Chat

STATUS = {"state": "locked", "reason": "no face <seen>", "since": 1760000000, "override_until": 0,
          "camera": {"status": "ok"}, "faces": [{"name": "ajay", "score": 0.91}, {"name": None, "score": 0.3}]}
ALERT = InlineKeyboardMarkup([[Btn("Lock", callback_data="fg:lock"), Btn("Unlock", callback_data="fg:unlock")]])


def daemon(monkeypatch, status=None, fail=None) -> list:
    """face_guard.call replaced by a recorder; fail = reason -> the daemon is 'unreachable'."""
    calls = []

    async def call(method, path):
        calls.append((method, path))
        if fail:
            raise face_guard.Unreachable(fail)
        return dict(status or STATUS)

    monkeypatch.setattr(face_guard, "call", call)
    monkeypatch.setattr(face_guard, "URL", "http://127.0.0.1:8765")
    return calls


def alert(chat: Chat) -> int:
    """A message of the daemon itself: it uses the same token, the bot has not sent it."""
    return chat._add("Face Guard: a stranger", ALERT, old=False, fixed=False, mine=False, kw={})


def test_the_guard_page_from_the_command_and_from_the_pc(two, monkeypatch):
    calls = daemon(monkeypatch)

    async def run():
        chat = Chat()
        await chat.command("/guard")
        first = chat.text()
        await chat.command("/start")
        await chat.tap("mercy")
        await chat.tap("Face Guard")
        assert calls == [("GET", "/api/status")] * 2
        for text in (first, chat.text()):
            assert "mercy › Face Guard" in text and "● Locked" in text and "Reason: no face <seen>" in text
            assert "Camera: ok" in text and "2025-10-09" in text or "2025-10-10" in text   # since, as local time
            assert "ajay (0.91)" in text and "unknown (0.30)" in text
        assert [b.callback_data for b in chat.buttons()] == ["fg:lock", "fg:unlock", "m:mercy", "fg:status"]
        await chat.tap("‹ mercy")
        assert "Face Guard" in chat.labels()

    asyncio.run(run())


def test_the_other_pc_offers_no_face_guard(two, monkeypatch):
    daemon(monkeypatch)
    two[1].answers["info"] = INFO

    async def run():
        chat = Chat()
        await chat.command("/start")
        await chat.tap("girni")
        assert "Face Guard" not in chat.labels()

    asyncio.run(run())


def test_lock_unlock_and_refresh_in_the_panel(two, monkeypatch):
    async def run():
        chat = Chat()
        daemon(monkeypatch)
        await chat.command("/guard")
        paused = dict(STATUS, state="paused", override_until=1760003600)
        for label, status, path, head in (("Lock", STATUS, "/api/lock", "✓ Lock sent."),
                                          ("Unlock", paused, "/api/unlock", "✓ Unlock sent.")):
            calls = daemon(monkeypatch, status)
            await chat.tap(label)
            assert calls == [("POST", path), ("GET", "/api/status")] and head in chat.text() and "Camera: ok" in chat.text()
        assert "◐ Paused" in chat.text() and "Paused until:" in chat.text()
        calls = daemon(monkeypatch, paused)
        await chat.tap("Refresh")
        assert await chat.tap("Refresh") == ["Nothing new"] and calls == [("GET", "/api/status")] * 2
        assert len(chat.bot_messages()) == 1

    asyncio.run(run())


def test_the_buttons_of_an_alert_act_on_that_alert(two, monkeypatch):
    calls = daemon(monkeypatch)

    async def run():
        chat = Chat()
        ident = alert(chat)
        assert await chat.press("fg:lock", ident) == [""]
        assert calls == [("POST", "/api/lock"), ("GET", "/api/status")] and "✓ Lock sent." in chat.text(ident)
        assert [b.callback_data for b in chat.buttons(ident)] == ["fg:lock", "fg:unlock", "fg:status"]   # no way back
        await chat.press("fg:status", ident)

        async def not_modified(*a, **kw):
            raise BadRequest("Message is not modified: exactly the same")

        chat.edit_message_text = not_modified
        await chat.press("fg:status", ident)                                      # nothing new: no error
        assert len(chat.bot_messages()) == 1

    asyncio.run(run())


def test_a_photo_alert_gets_a_status_message_of_its_own(two, monkeypatch):
    daemon(monkeypatch)

    async def run():
        chat = Chat()
        photo = alert(chat)
        await chat.press("fg:unlock", photo, photo=True)
        assert chat.text(photo) == "Face Guard: a stranger"                       # a photo has no text to edit
        assert "✓ Unlock sent." in chat.text(chat.last) and "Camera: ok" in chat.text(chat.last)

    asyncio.run(run())


def test_a_daemon_that_is_down(two, monkeypatch):
    daemon(monkeypatch, fail="All connection attempts failed")

    async def run():
        chat = Chat()
        await chat.command("/guard")
        assert "✕ Face Guard does not answer: All connection attempts failed" in chat.text()
        assert chat.labels() == ["↻ Try again", "‹ mercy"]
        ident = alert(chat)
        await chat.press("fg:lock", ident)
        assert chat.text(chat.last) == "✕ Face Guard does not answer: All connection attempts failed"

    asyncio.run(run())


def test_learning_buttons_approve_or_forget_the_view_then_drop_the_buttons(two, monkeypatch):
    async def run():
        chat = Chat()
        for data, call, word in (("fg:ok:0123456789ab", ("POST", "/api/learning/items/0123456789ab/approve"), "Learned"),
                                 ("fg:no:0123456789ab", ("DELETE", "/api/learning/items/0123456789ab"), "Forgotten")):
            calls = daemon(monkeypatch, {"ok": True})
            photo = alert(chat)
            assert await chat.press(data, photo, photo=True) == [""]
            assert calls == [call] and word in chat.text(chat.last) and chat.messages[photo].markup is None
        for bad in ("fg:ok:../../api/lock", "fg:no:0123456789AB", "fg:ok:"):     # never build a path from junk
            calls = daemon(monkeypatch)
            sent = len(chat.messages)
            await chat.press(bad, alert(chat))
            assert calls == [] and len(chat.messages) == sent + 1
        daemon(monkeypatch, fail="not waiting for approval (HTTP 409)")
        await chat.press("fg:ok:0123456789ab", alert(chat))
        assert chat.text(chat.last) == "✕ Face Guard: not waiting for approval (HTTP 409)"      # DESIGN.md: no emoji
        daemon(monkeypatch, {"ok": True})
        await chat.press("fg:ok:0123456789ab", alert(chat))
        assert chat.text(chat.last).startswith("✓ Learned.")
        await chat.press("fg:no:0123456789ab", alert(chat))
        assert chat.text(chat.last).startswith("✕ Forgotten.")

    asyncio.run(run())


def test_a_stranger_reaches_no_daemon(two, monkeypatch):
    monkeypatch.setattr(ui, "ALLOWED", {7})
    calls = daemon(monkeypatch)

    async def run():
        chat = Chat()
        await chat.command("/guard")
        ident = alert(chat)
        for data in ("fg:unlock", "fg:lock", "fg:status", "fg:ok:0123456789ab"):
            assert await chat.press(data, ident) == [ui.DENY_TEXT]
        assert calls == []

    asyncio.run(run())


def test_what_a_daemon_says_wrongly_is_shown_not_thrown():
    text = face_guard.status_text({"state": "locked", "reason": "r" * 5000, "since": 1e20, "override_until": "soon",
                                   "camera": "broken", "faces": [1, {"name": 7, "score": "high"}, *[{"name": "x"}] * 40]})
    assert "● <b>Locked</b>" in text and "Camera: ?" in text and "7 (0.00)" in text and "more" in text and len(text) < 1000
    assert "Faces: none" in face_guard.status_text({"state": "locked", "faces": 3})


def test_the_client_goes_straight_to_the_daemon_whatever_proxy_is_set(monkeypatch):
    class Daemon(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"state": "locked"}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Daemon) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
            monkeypatch.setenv(name, "http://127.0.0.1:1")                 # a proxy that is not there
        monkeypatch.delenv("NO_PROXY", raising=False)
        monkeypatch.delenv("no_proxy", raising=False)
        monkeypatch.setattr(face_guard, "URL", f"http://127.0.0.1:{server.server_address[1]}")
        try:
            assert asyncio.run(face_guard.call("GET", "/api/status")) == {"state": "locked"}
        finally:
            server.shutdown()
    monkeypatch.setattr(face_guard, "URL", "http://[not an address")
    with pytest.raises(face_guard.Unreachable):
        asyncio.run(face_guard.call("GET", "/api/status"))


def test_the_client_sends_its_header_and_maps_failures(monkeypatch):
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, req.url.path, req.headers.get("x-face-guard")))
        if req.url.path == "/api/lock":
            return httpx.Response(409, json={"error": "disarmed"})
        if req.url.path == "/api/unlock":
            return httpx.Response(200, text="<html>not json</html>")
        return httpx.Response(200, json={"state": "locked"})

    real = httpx.AsyncClient
    monkeypatch.setattr(face_guard.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    assert asyncio.run(face_guard.call("GET", "/api/status")) == {"state": "locked"}
    with pytest.raises(face_guard.Unreachable, match="disarmed"):
        asyncio.run(face_guard.call("POST", "/api/lock"))
    with pytest.raises(face_guard.Unreachable):
        asyncio.run(face_guard.call("POST", "/api/unlock"))
    assert seen == [("GET", "/api/status", "1"), ("POST", "/api/lock", "1"), ("POST", "/api/unlock", "1")]
    monkeypatch.setattr(face_guard.httpx, "AsyncClient", real)
    monkeypatch.setattr(face_guard, "URL", "http://127.0.0.1:1")          # nothing listens: connection refused
    with pytest.raises(face_guard.Unreachable):
        asyncio.run(face_guard.call("GET", "/api/status"))
