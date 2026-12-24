"""Two PCs: the cards of /start, buttons that stay with their PC, the call through ssh, and which PC listens to Telegram."""
import asyncio
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from telegram.error import Conflict

import agent
import bot
import github
import github_ui
import lead
import pcs
import ui
from pcs import PCS, Offline, Pc, read_pcs
from test_core import buttons, fake_update
from test_core import test_socket as own_tmux  # noqa: F401 (a fixture for every test here too: a tmux server of its own)

INFO = {"account": "me@example.com (Max)", "logged_in": True, "github": "octo", "sessions": 2, "free_gb": 19, "total_gb": 31, "busy": 12}
FRESH = {**INFO, "account": "nobody (logged out)", "logged_in": False, "github": "", "sessions": 0}


class FakePc:
    """A PC that answers from a table; an operation that is not in it means that the PC is offline."""

    def __init__(self, index: int, name: str, here: bool, **answers):
        self.index, self.name, self.here, self.answers, self.calls = index, name, here, answers, []

    async def call(self, op, wait=20, **args):
        self.calls.append((op, args))
        if op not in self.answers:
            raise Offline(self.name)
        answer = self.answers[op]
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def two(monkeypatch):
    """mercy (here) and girni in place of the real list."""
    monkeypatch.setattr(ui, "ALLOWED", {1})
    before = PCS[:]
    PCS[:] = [FakePc(0, "mercy", True, info=INFO), FakePc(1, "girni", False, info=FRESH)]
    yield PCS
    PCS[:] = before


def ctx():
    return SimpleNamespace(chat_data={})


def send(text: str, c):
    upd, msg, _ = fake_update(1, text)
    asyncio.run(bot.on_text(upd, c))
    return msg


def tap(data: str, c):
    upd, msg, _ = fake_update(1, data=data)
    asyncio.run(bot.on_button(upd, c))
    return msg


def start(c):
    upd, msg, _ = fake_update(1, "/start")
    asyncio.run(bot.cmd_start(upd, c))
    return msg


# --- /start: one card for each PC that answers ---

def test_start_shows_one_card_for_each_pc_that_is_online(two):
    msg = start(ctx())
    assert "2 of 2 online" in msg.sent[0] and len(msg.sent) == 3
    assert "mercy" in msg.sent[1] and "me@example.com" in msg.sent[1] and "2 Claude sessions" in msg.sent[1]
    assert "girni" in msg.sent[2] and "not logged in" in msg.sent[2]
    assert [b.callback_data for b in buttons(msg.markups[1])] == ["pc:0"]
    assert "octo" in msg.sent[1] and "GitHub is not logged in" in msg.sent[2]
    assert [b.callback_data for b in buttons(msg.markups[2])] == ["pc:1", "acct:switch:1", "gh:1"]   # no logins there yet: offer them

    del two[1].answers["info"]                                                  # girni is switched off
    msg = start(ctx())
    assert "1 of 2 online" in msg.sent[0] and len(msg.sent) == 2 and "mercy" in msg.sent[1]


def test_a_pc_that_answers_with_an_error_is_named(two):
    two[1].answers["info"] = RuntimeError("no module named x")
    msg = start(ctx())
    assert "1 of 2 online" in msg.sent[0] and "girni: no module named x" in msg.sent[0]


def test_nothing_happens_on_any_pc_before_one_is_chosen(two):
    c = ctx()
    for text in (bot.LIST, bot.RUNNING, bot.HOME, "ppl"):
        assert "Which PC" in send(text, c).sent[0]
    assert {op for pc in two for op, _ in pc.calls} == {"info"}

    msg = tap("pc:1", c)
    assert "girni" in msg.sent[0]
    keys = [b.text for row in msg.markups[0].keyboard for b in row]
    assert bot.SWITCH in keys and bot.GUARD not in keys                         # Face Guard watches mercy's screen only
    two[1].answers["running"] = []
    assert "girni" in send(bot.RUNNING, c).sent[0]
    assert "Which PC" in send(bot.SWITCH, c).sent[0] and "pc" not in c.chat_data
    tap("pc:1", c)
    start(c)
    assert "pc" not in c.chat_data                                              # /start asks again


def test_a_stranger_gets_no_card(two, monkeypatch):
    monkeypatch.setattr(ui, "ALLOWED", {7})
    assert start(ctx()).sent == [ui.DENY_TEXT] and tap("pc:1", ctx()).sent == []
    assert two[0].calls == two[1].calls == []


# --- a button stays with the PC it was made for ---

def test_buttons_of_girni_act_on_girni_after_mercy_was_chosen(two):
    girni = two[1]
    girni.answers |= {"projects": {"root": "/g", "names": ["PPL_COUNT"]}, "folder": {"path": "/g/PPL_COUNT", "running": False},
                      "chats": [{"id": "c1", "title": "old chat", "mtime": 0}], "running": [{"name": "rc-x", "folder": "/g/x", "dead": False}],
                      "stop": None, "open_chat": {"session": "rc-PPL_COUNT", "url": "https://claude.ai/code/s", "state": "running",
                                                  "reused": False, "tail": ""}}
    c = ctx()
    tap("pc:1", c)
    project = buttons(send(bot.LIST, c).markups[0])[0]
    stop = buttons(send(bot.RUNNING, c).markups[0])[1]
    tap("pc:0", c)                                                              # from here on mercy is chosen

    new, resume = buttons(tap(project.callback_data, c).markups[0])
    assert "Started" in tap(new.callback_data, c).sent[-1]
    chat = buttons(tap(resume.callback_data, c).markups[0])[0]
    assert "Resumed" in tap(chat.callback_data, c).sent[-1]
    assert [args for op, args in girni.calls if op == "open_chat"] == [{"path": "/g/PPL_COUNT", "chat": None},
                                                                      {"path": "/g/PPL_COUNT", "chat": "c1"}]
    assert "Stopped rc-x on girni" in tap(stop.callback_data, c).sent[-1] and ("stop", {"names": ["rc-x"]}) in girni.calls
    assert two[0].calls == []


def test_the_login_goes_to_the_pc_of_the_card(two):
    girni, c = two[1], ctx()
    girni.answers |= {"login": {"url": "https://claude.com/oauth/authorize?x", "screen": ""},
                      "login_code": {"result": "ok", "screen": "Email: me@example.com", "running": []}}
    assert "girni" in tap("acct:switch:1", c).sent[0]
    assert "Open the Claude login" in send("me@example.com", c).sent[-1]
    assert "girni" in send("a_long_code_0123456789#state", c).sent[-1]
    assert [op for op, _ in girni.calls] == ["login", "login_code"] and two[0].calls == []


# --- GitHub: a one-time code for the phone, on the PC of the button ---

FAKE_GH = """#!/bin/sh
case "$1 $2" in
  "auth login")
    echo "! First copy your one-time code: AB12-CD34"
    echo "Open this URL to continue in your web browser: https://github.com/login/device"
    echo "$@" > "$HOME/asked"
    while [ ! -e "$HOME/entered" ]; do sleep 0.1; done
    grep -q good "$HOME/entered" || { echo "authorization was denied"; exit 1; }
    touch "$HOME/token" ;;
  "auth setup-git") ;;
  "api user") [ -e "$HOME/token" ] && echo octo || { echo "please run:  gh auth login" >&2; exit 4; } ;;
esac
"""


def test_github_login_against_a_fake_gh(tmp_path, monkeypatch):
    """Real tmux and login shell: the code comes out, waiting ends when he entered it, and a refusal is told."""
    (tmp_path / ".local/bin").mkdir(parents=True)
    fake = tmp_path / ".local/bin/gh"
    fake.write_text(FAKE_GH)
    fake.chmod(0o755)
    (tmp_path / ".zshrc").touch()                                               # without one zsh asks its questions for new users
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(github, "GH", str(fake))
    monkeypatch.setenv("GITHUB_SCOPES", "workflow,delete_repo")

    async def run():
        assert await github.user() == ""
        assert await github.start() == "AB12-CD34"
        assert await github.result("AB12-CD34", 1) == "pending" and await github.result("ZZ99-ZZ99", 1) == "gone"
        (tmp_path / "entered").write_text("good")
        assert await github.result("AB12-CD34", 10) == "ok" and await github.user() == "octo"
        asked = (tmp_path / "asked").read_text()
        assert "--insecure-storage" in asked and "--scopes workflow,delete_repo" in asked and "logout" not in asked
        (tmp_path / "entered").write_text("no")
        await github.start()
        assert await github.result("AB12-CD34", 10) == "failed" and "denied" in await github.screen()
        assert await agent.sessions.list_sessions() == []                       # never listed as a project session

    asyncio.run(run())


def test_the_bot_sends_the_code_and_says_when_the_pc_is_logged_in(two):
    girni, c = two[1], ctx()
    girni.answers |= {"github": "", "github_login": {"code": "AB12-CD34", "screen": ""},
                      "github_result": {"state": "ok", "user": "octo", "screen": ""}}
    tap("pc:1", c)
    offer = buttons(send(bot.GITHUB, c).markups[0])[0]
    tap("pc:0", c)                                                              # the button stays with girni

    async def run():
        upd, msg, _ = fake_update(1, data=offer.callback_data)
        await bot.on_button(upd, c)
        assert "AB12-CD34" in msg.sent[-1] and "github.com/login/device" in msg.sent[-1]
        await asyncio.gather(*github_ui.WAITING)
        return msg

    msg = asyncio.run(run())
    assert "girni is logged in as octo" in msg.sent[-1]
    assert ("github_result", {"code": "AB12-CD34"}) in girni.calls and two[0].calls == []

    girni.answers["github_login"] = {"code": None, "screen": "gh: no network"}
    assert "no network" in tap("gh:1", c).sent[-1]


def test_an_old_button_never_meets_a_new_list_after_a_restart():
    assert next(ui.LIST_IDS) > 1_000_000_000


def test_session_buttons_fit_into_telegrams_limit():
    longest = agent.sessions.tmux_name("x" * 200)
    for b in buttons(bot.session_buttons(Pc(1, "girni", False), longest)):
        assert len(b.callback_data.encode()) <= 64


# --- the list of PCs and the way to the other one ---

def test_read_pcs():
    on_mercy = read_pcs("mercy, girni=docketrun@10.0.0.2:Documents/bot", "mercy")
    assert on_mercy == [Pc(0, "mercy", True), Pc(1, "girni", False, "docketrun@10.0.0.2", "Documents/bot")]
    on_girni = read_pcs("mercy,girni", "girni")
    assert [pc.here for pc in on_girni] == [False, True] and [pc.index for pc in on_girni] == [0, 1]
    assert read_pcs("", "")[0].here
    with pytest.raises(SystemExit):
        read_pcs("mercy,girni", "gurni")
    with pytest.raises(Offline):                                                # girni has no address of mercy
        asyncio.run(on_girni[0].call("info"))


def test_call_through_ssh_runs_the_agent_there(tmp_path, monkeypatch):
    """`sh` in place of ssh: it drops the address and runs the same command line on this PC, in a process of its own."""
    monkeypatch.setattr(pcs, "SSH", ["sh", "-c", 'cd && eval "$2"', "ssh"])
    docs, code = tmp_path / "Documents", tmp_path / "Documents" / "CODE_FILES"
    monkeypatch.setenv("PROJECTS_ROOT", f"{code}:{docs}")
    for made in (code / "new app", docs / "a b'c", docs / "new app"):
        made.mkdir(parents=True)
    girni = Pc(1, "girni", False, "user@host", str(Path(__file__).parent))
    listing = asyncio.run(girni.call("projects"))                               # both folders, CODE_FILES itself is no project
    assert listing == {"root": f"{code} and {docs}", "names": ["new app", "Documents/a b'c", "Documents/new app"]}
    for name, path in (("new app", code / "new app"), ("Documents/new app", docs / "new app"), ("", Path.home())):
        assert asyncio.run(girni.call("folder", name=name))["path"] == str(path)
    for name in ("../etc", "Documents/..", "Documents/nothing", "other/new app"):
        assert asyncio.run(girni.call("folder", name=name)) is None
    with pytest.raises(RuntimeError, match="system"):                           # not in the list of actions
        asyncio.run(girni.call("system", command="id"))


def test_a_pc_that_does_not_answer_is_offline(monkeypatch):
    girni = Pc(1, "girni", False, "user@host")
    monkeypatch.setattr(pcs, "SSH", ["sh", "-c", "exit 255"])                   # what ssh does when it gets no connection
    with pytest.raises(Offline, match="girni"):
        asyncio.run(girni.call("info"))
    monkeypatch.setattr(pcs, "SSH", ["sh", "-c", "exec sleep 30"])
    t0 = time.monotonic()
    with pytest.raises(Offline):
        asyncio.run(girni.call("info", 0.3))
    assert time.monotonic() - t0 < 5
    monkeypatch.setattr(pcs, "SSH", ["sh", "-c", "echo no such file >&2; exit 1"])
    with pytest.raises(RuntimeError, match="no such file"):
        asyncio.run(girni.call("info"))


def test_the_agent_takes_its_two_settings_from_the_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("PROJECTS_ROOT", raising=False)
    monkeypatch.setenv("CLAUDE_CMD", "from the service")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    env = tmp_path / ".env"
    env.write_text('# comment\nTELEGRAM_BOT_TOKEN=1:x\nPROJECTS_ROOT="/srv/my projects"\nCLAUDE_CMD=claude x\n')
    try:
        agent.read_env(env)
        assert agent.roots() == [Path("/srv/my projects")] and agent.claude_cmd() == ["from", "the", "service"]
        assert "TELEGRAM_BOT_TOKEN" not in os.environ
    finally:
        os.environ.pop("PROJECTS_ROOT", None)


def test_info_is_plain_json(monkeypatch):
    info = json.loads(json.dumps(asyncio.run(agent.info())))
    assert set(info) == set(INFO) and 0 < info["free_gb"] <= info["total_gb"]


# --- who listens ---

class FakeUpdater:
    def __init__(self):
        self.running, self.started = False, []

    async def start_polling(self, **kw):
        self.running = True
        self.started.append(kw)

    async def stop(self):
        self.running = False


def listener(here_first: bool):
    app = SimpleNamespace(updater=FakeUpdater())
    return lead.Listener(app, [Pc(0, "mercy", here_first), Pc(1, "girni", not here_first)]), app.updater


def test_the_second_pc_listens_only_while_the_first_is_silent(monkeypatch):
    girni, updater = listener(here_first=False)
    age = [5.0]
    monkeypatch.setattr(lead, "silent_for", lambda: age[0])

    async def run():
        await girni.step()
        assert not updater.running
        age[0] = lead.SILENT + 1                                                # mercy is switched off
        await girni.step()
        assert updater.running and updater.started[0]["drop_pending_updates"] is False   # his /start still gets its answer
        age[0] = 2.0                                                            # mercy is back
        await girni.step()
        assert not updater.running

        age[0] = 999.0                                                          # only the way between the two is broken
        await girni.step()
        girni.on_error(Conflict("terminated by other getUpdates request"))      # Telegram says that mercy listens
        await girni.step()
        assert not updater.running
        girni.hold = time.monotonic()                                           # later it tries again
        await girni.step()
        assert updater.running

    asyncio.run(run())


def test_the_first_pc_always_listens_and_tells_the_others(monkeypatch):
    mercy, updater = listener(here_first=True)
    heard, beats = [["girni"]], []

    async def beat(_):
        beats.append(1)
        return heard[0]

    monkeypatch.setattr(lead, "beat", beat)
    monkeypatch.setattr(lead, "CHECK", -1)                                      # no pause for girni to stop in this test

    async def run():
        await mercy.step()
        assert updater.running and beats
        heard[0] = []                                                           # girni is switched off
        await mercy.step()
        mercy.on_error(Conflict("girni was still listening"))
        await mercy.step()
        assert updater.running and len(updater.started) == 1 and len(beats) == 3

    asyncio.run(run())


def test_beat_reaches_the_file_that_the_other_pc_looks_at(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert lead.silent_for() == float("inf")
    monkeypatch.setattr(pcs, "SSH", ["sh", "-c", 'cd && eval "$2"', "ssh"])
    others = [Pc(0, "mercy", True), Pc(1, "girni", False, "user@host"), Pc(2, "nowhere", False)]
    assert asyncio.run(lead.beat(others)) == ["girni"]
    assert (Path(tmp_path) / lead.MARK).exists() and lead.silent_for() < 5
