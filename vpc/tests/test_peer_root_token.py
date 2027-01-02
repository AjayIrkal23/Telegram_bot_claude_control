"""A new token, another bot (contracts 27.7): asked at Telegram first, both files or none, never through a link, the
old chat told with the old token, the service started anew. Telegram is a stand-in; `systemctl` is only recorded."""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from vpc.common.protocol import VpcError
from vpc.root import bottoken, envline
from vpc.root.areas import pcs as verbs
from vpc.tests.fixtures.rootdevices import PIN
from vpc.tests.fixtures.rootlab import BOT, TOKEN, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.test_peer_root_lab import invite, peered

OTHER = "555555:ZYXWVUTSRQPONMLKJIHGFEDCBA9876543210"
SAME = f"{BOT}:NEWnewNEWnewNEWnewNEWnewNEWnew012345"


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        token, method = self.path[1:].split("/")
        token = token.removeprefix("bot")
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        server = self.server
        server.calls.append((token, method, body))
        number = int(token.split(":")[0])
        result = {"getMe": {"id": number, "username": f"bot{number}_bot", "first_name": "Helper"},
                  "getWebhookInfo": {"url": server.webhook}, "getMyCommands": []}.get(method, True)
        status = 401 if token in server.unknown else 403 if method == "sendChatAction" and server.unstarted else 200
        data = json.dumps({"ok": status == 200, "result": result}).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def api():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.calls, server.webhook, server.unknown, server.unstarted = [], "", set(), False
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def ready(it, api):
    peered(it)
    it.core.config.bot_api = f"http://127.0.0.1:{api.server_port}"
    folder = it.folder / "state" / "home" / ".config" / "claude-rc-bot"
    folder.mkdir(parents=True)
    (folder / "bot.env").write_text(f"# his\nPC_NAME=mercy\nTELEGRAM_BOT_TOKEN={TOKEN}\nOTHER=1\n")
    return folder / "bot.env"


def restarts(it) -> int:
    return it.argvs().count(["systemctl", "restart", "claude-rc-bot"])


@scenario
async def test_check_says_who_the_token_is(lab, api):
    async with lab() as it:
        ready(it, api)
        assert await bottoken.check(it.core, SAME) == {
            "id": BOT, "username": f"bot{BOT}_bot", "name": "Helper", "webhook": None, "same": True, "started": True}
        api.webhook, api.unstarted = "https://hooks.example.org/x/secret", True
        found = await bottoken.check(it.core, OTHER)
        assert (found["same"], found["started"], found["webhook"]) == (False, False, "hooks.example.org")
        api.unknown.add(OTHER)
        await refused(bottoken.check(it.core, OTHER), "not_found")
        await refused(bottoken.check(it.core, "not a token"), "bad_args")
        assert not it.audit("bot_token")


@scenario
async def test_the_same_bot_with_a_new_token_changes_both_files_and_nothing_else(lab, api):
    async with lab() as it:
        theirs = ready(it, api)
        assert await bottoken.put(it.core, SAME) == {"username": f"bot{BOT}_bot", "same": True}
        assert theirs.read_text() == f"# his\nPC_NAME=mercy\nTELEGRAM_BOT_TOKEN={SAME}\nOTHER=1\n"
        assert (it.folder / "bot.env").read_text() == f"TELEGRAM_BOT_TOKEN={SAME}\n"
        assert it.core.config.token == SAME and it.core.config.bot_ids == [BOT]
        assert it.core.notices.api.config.token == SAME
        assert restarts(it) == 1
        assert not [c for c in api.calls if c[1] in ("sendMessage", "deleteWebhook", "setChatMenuButton")]
        line = it.audit("bot_token")[-1]
        assert line["detail"] == {"username": f"bot{BOT}_bot", "same": True}
        assert SAME not in str(it.audit()) and TOKEN not in str(it.audit())
        assert json.loads((it.folder / "page.json").read_text())["bot"] == f"bot{BOT}_bot"


@scenario
async def test_another_bot_says_goodbye_with_the_old_token_and_changes_the_id(lab, api):
    async with lab() as it:
        ready(it, api)
        invite(it, bot=True)
        mode = (it.folder / "root.json").stat().st_mode
        await bottoken.put(it.core, OTHER)
        said = [c for c in api.calls if c[1] == "sendMessage"]
        assert said == [(TOKEN, "sendMessage", {"chat_id": it.core.config.owner_ids[0],
                                                "text": "mercy has a chat of its own now: @bot555555_bot."})]
        assert [c[0] for c in api.calls if c[1] == "setChatMenuButton"] == [TOKEN]
        assert it.core.config.bot_ids == [555555]
        stored = json.loads((it.folder / "root.json").read_text())
        assert stored["bot_ids"] == [555555] and stored["pc"] == "mercy"
        assert (it.folder / "root.json").stat().st_mode == mode
        assert it.core.invites.pending()["invite"] is None and restarts(it) == 1


@scenario
async def test_refused_before_anything_changes(lab, api):
    async with lab() as it:
        theirs = ready(it, api)
        before = theirs.read_text()
        api.unstarted = True
        assert (await refused(bottoken.put(it.core, OTHER), "refused")).msg == "Tap Start in @bot555555_bot first."
        api.unstarted, api.webhook = False, "https://hooks.example.org/x"
        error = await refused(bottoken.put(it.core, OTHER), "refused")
        assert "hooks.example.org" in error.msg and "/x" not in error.msg
        assert theirs.read_text() == before and restarts(it) == 0 and it.core.config.token == TOKEN
        assert not [c for c in api.calls if c[1] in ("sendMessage", "deleteWebhook")]
        await bottoken.put(it.core, OTHER, take=True)
        assert [c[0] for c in api.calls if c[1] == "deleteWebhook"] == [OTHER]


@scenario
async def test_both_files_or_none_and_never_through_a_link(lab, api):
    async with lab() as it:
        theirs = ready(it, api)
        real = theirs.with_name("elsewhere")
        theirs.rename(real)
        theirs.symlink_to(real)
        before = real.read_text()
        await refused(bottoken.put(it.core, SAME), "failed")
        assert real.read_text() == before and theirs.is_symlink()
        assert (it.folder / "bot.env").read_text() == f"TELEGRAM_BOT_TOKEN={TOKEN}\n"
        assert it.core.config.token == TOKEN and restarts(it) == 0


@scenario
async def test_the_bots_file_written_too_late_leaves_both_as_they_were(lab, api, monkeypatch):
    async with lab() as it:
        theirs = ready(it, api)
        before = theirs.read_text()

        async def slow(*_):
            raise VpcError("timeout", "runuser took too long.")
        monkeypatch.setattr(bottoken, "_as_user", slow)
        await refused(bottoken.put(it.core, SAME), "failed")
        assert theirs.read_text() == before
        assert (it.folder / "bot.env").read_text() == f"TELEGRAM_BOT_TOKEN={TOKEN}\n"
        assert it.core.config.token == TOKEN and restarts(it) == 0


@scenario
async def test_a_bot_that_does_not_start_in_time_leaves_the_change_complete(lab, api, monkeypatch):
    """The line of an invitation holds the old bot's token: it has to go also then."""
    async with lab() as it:
        ready(it, api)
        invite(it, bot=True)

        async def stuck(argv, **_):
            raise VpcError("timeout", "systemctl took too long.")
        monkeypatch.setattr(it.core, "run", stuck)
        await refused(bottoken.put(it.core, OTHER), "timeout")
        assert it.core.invites.pending()["invite"] is None and it.audit("bot_token")
        assert json.loads((it.folder / "page.json").read_text())["bot"] == "bot555555_bot"


def test_the_line_writer_adds_the_line_and_keeps_the_rest(tmp_path):
    path = tmp_path / "bot.env"
    path.write_text("A=1")
    envline.put(str(path), "T")
    assert path.read_text() == "A=1\nTELEGRAM_BOT_TOKEN=T\n" and path.stat().st_mode & 0o777 == 0o600
    envline.put(str(tmp_path / "new.env"), "T")
    assert (tmp_path / "new.env").read_text() == "TELEGRAM_BOT_TOKEN=T\n"
    assert not list(tmp_path.glob(".*.new"))
    with pytest.raises(OSError):
        envline.put(str(tmp_path / "no" / "bot.env"), "T")


def test_as_root_the_users_file_is_written_as_the_user(lab, monkeypatch):
    ran = []

    async def run(argv, input=None, timeout=60, env=None):
        ran.append((argv, input))
        return 0, "", ""

    @scenario
    async def body():
        async with lab() as it:
            monkeypatch.setattr(it.core, "run", run)
            monkeypatch.setattr(os, "geteuid", lambda: 0)
            await bottoken._as_user(it.core, "/home/u/.config/claude-rc-bot/bot.env", SAME)
            monkeypatch.undo()

    body()
    (argv, given), = ran
    assert argv[:2] == ["/usr/sbin/runuser", "-u"] and argv[-1].endswith("bot.env") and argv[-2].endswith("envline.py")
    assert given == SAME and SAME not in " ".join(argv)


@scenario
async def test_the_verbs_of_the_app(lab, api):
    async with lab() as it:
        ready(it, api)
        phone = await it.ready()
        secret = phone.seal(pin=PIN, secret={"token": SAME})
        checked = await phone.act("vpc.bot.check", {}, seal=secret)
        assert checked["result"]["same"] is True
        done = await phone.act("vpc.bot.set", {}, seal=phone.seal(pin=PIN, secret={"token": SAME}))
        assert done["result"] == {"username": f"bot{BOT}_bot", "same": True}
        await refused(phone.act("vpc.bot.set", {}, seal=phone.seal(pin=PIN)), "bad_args")
        made = await phone.act("vpc.pc.invite", {"bot": False, "login": False}, seal=phone.seal(pin=PIN))
        assert set(made["result"]) == {"reply"}                      # sealed: the line is a secret
        assert it.core.invites.pending()["invite"]
        await phone.act("vpc.pc.uninvite", {})
        assert it.core.invites.pending()["invite"] is None
        await phone.act("vpc.pc.forget", {"host": "old-laptop"}, seal=phone.seal(pin=PIN))
        assert {"event": "forget", "name": "old-laptop", "host": "old-laptop"} in it.events
        await refused(phone.act("vpc.pc.alone", {"host": "pc-x.docketrun.in", "yes": True},
                                seal=phone.seal(pin=PIN)), "not_found")
        assert set(verbs.VERBS) == {"vpc.pc.invite", "vpc.pc.uninvite", "vpc.pc.forget", "vpc.pc.alone",
                                    "vpc.bot.check", "vpc.bot.set"}
        assert set(bottoken.ROOT) == {"bot"} and not bottoken.OPS and not bottoken.ADMIN
