"""The part of a change of bot at Telegram (contracts 27.7): the last message, the entry off the old list, the menu
button back. Against a stand-in; each step that fails is a note and stops nothing."""
import asyncio
import hashlib
import http.client
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from vpc.common import botmove

TOKEN = "77:abcdefghijklmnopqrstuvwxyz012345"


class Stub(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.calls, self.commands, self.refuse = [], [], set()
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        method = self.path.rsplit("/", 1)[1]
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((self.path.split("/")[1], method, body))
        refused = method in self.server.refuse
        result = self.server.commands if method == "getMyCommands" else True
        answer = {"ok": False, "description": f"Unauthorized {TOKEN}"} if refused else {"ok": True, "result": result}
        data = json.dumps(answer).encode()
        self.send_response(401 if refused else 200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def stub():
    server = Stub()
    yield server
    server.shutdown()
    server.server_close()


def entry(command: str, name: str) -> dict:
    return {"command": command, "description": json.dumps({"n": name, "h": f"{name}.example"})}


def leave(stub, **kw) -> list[str]:
    return asyncio.run(botmove.leave(TOKEN, 42, "desk", "desk has a chat of its own now: @new_bot.", stub.url, **kw))


def test_the_three_steps_with_the_old_token(stub, tmp_path, monkeypatch):
    (tmp_path / "machine-id").write_text("abc\n")
    monkeypatch.setattr(botmove, "MACHINE", tmp_path / "machine-id")
    mine = "pc_" + hashlib.sha256(b"vpc pcabc").hexdigest()[:8]
    other, start = entry("pc_11112222", "box"), {"command": "status", "description": "Status"}
    stub.commands = [other, entry(mine, "renamed"), start]
    assert leave(stub) == []
    assert [call[1] for call in stub.calls] == ["sendMessage", "getMyCommands", "setMyCommands", "setChatMenuButton"]
    assert all(call[0] == f"bot{TOKEN}" for call in stub.calls)
    assert stub.calls[0][2] == {"chat_id": 42, "text": "desk has a chat of its own now: @new_bot."}
    scope = {"scope": {"type": "chat", "chat_id": 42}, "language_code": "eo"}
    assert stub.calls[1][2] == scope
    assert stub.calls[2][2] == {**scope, "commands": [other, start]}
    assert stub.calls[3][2] == {"chat_id": 42, "menu_button": {"type": "commands"}}


def test_an_entry_of_the_same_name_goes_too(stub, monkeypatch, tmp_path):
    monkeypatch.setattr(botmove, "MACHINE", tmp_path / "none")
    stub.commands = [entry("pc_99999999", "desk"), entry("pc_11112222", "box")]
    leave(stub)
    assert stub.calls[2][2]["commands"] == [entry("pc_11112222", "box")]


def test_no_entry_nothing_written(stub):
    stub.commands = [entry("pc_11112222", "box")]
    assert leave(stub) == []
    assert "setMyCommands" not in [call[1] for call in stub.calls]


def test_a_revoked_old_token_is_a_note_for_each_step_and_stops_nothing(stub):
    stub.refuse = {"sendMessage", "getMyCommands", "setChatMenuButton"}
    notes = leave(stub)
    assert len(notes) == 3 and [call[1] for call in stub.calls] == ["sendMessage", "getMyCommands", "setChatMenuButton"]
    assert not any(TOKEN in note for note in notes)


def test_an_answer_that_breaks_off_is_a_note_too(monkeypatch):
    def cut(*_, **__):
        raise http.client.IncompleteRead(b"{")
    monkeypatch.setattr(botmove.urllib.request, "urlopen", cut)
    notes = asyncio.run(botmove.leave(TOKEN, 42, "desk", "bye", "http://127.0.0.1:1"))
    assert len(notes) == 3 and not any(TOKEN in note for note in notes)


def test_nobody_answers(monkeypatch):
    notes = asyncio.run(botmove.leave(TOKEN, 42, "desk", "bye", "http://127.0.0.1:1"))
    assert len(notes) == 3 and not any(TOKEN in note for note in notes)
