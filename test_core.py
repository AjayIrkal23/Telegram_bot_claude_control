"""Folder listing/validation + real tmux session lifecycle (a fake command stands in for claude)."""
import asyncio
import json
import os
import shlex
import shutil
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

import agent
import history
import sessions
from pcs import PCS
from projects import list_projects, page, resolve_project

URL_CMD = ["sh", "-c", "echo 'Open: https://claude.ai/code/session_TEST.'; sleep 60"]


@pytest.fixture(autouse=True)
def test_socket(monkeypatch):
    """Every test gets its own tmux server: never the real `claude-rc` (its kill-server would end
    every live Claude session), and parallel runs don't kill each other's sessions."""
    monkeypatch.setattr(sessions, "SOCKET", f"claude-rc-test-{os.getpid()}")
    yield
    subprocess.run(["tmux", "-L", sessions.SOCKET, "kill-server"], capture_output=True)


def test_list_and_resolve(tmp_path: Path):
    for n in ("beta", "Alpha", ".hidden", "gamma dir"):
        (tmp_path / n).mkdir()
    (tmp_path / "file.txt").write_text("x")
    (tmp_path / "escape").symlink_to(tmp_path.parent)
    assert list_projects(tmp_path) == ["Alpha", "beta", "escape", "gamma dir"]
    assert resolve_project(tmp_path, "gamma dir") == tmp_path / "gamma dir"
    for bad in ("..", "../x", "", "file.txt", "missing", "escape", "a/b"):
        with pytest.raises(ValueError):
            resolve_project(tmp_path, bad)


def test_page():
    items = [str(i) for i in range(45)]
    first, pages = page(items, 0, 20)
    assert pages == 3 and first[0] == (0, "0") and len(first) == 20
    last, _ = page(items, 9, 20)  # clamped to the last page
    assert last == [(40, "40"), (41, "41"), (42, "42"), (43, "43"), (44, "44")]


def test_tmux_name():
    assert sessions.tmux_name("PPL COUNT") == "rc-PPL_COUNT"
    assert sessions.tmux_name("a.b:c") == "rc-a_b_c"
    assert len("x:" + sessions.tmux_name("z" * 200)) <= 64


def test_session_lifecycle(tmp_path: Path):
    folder = tmp_path / "My Proj"
    folder.mkdir()

    async def run():
        s = await sessions.start(folder, URL_CMD)
        assert await sessions.wait_for_url(s.name, 10) == "https://claude.ai/code/session_TEST"
        again = await sessions.start(folder, URL_CMD)          # reused, not duplicated
        assert again.name == s.name and len(await sessions.list_sessions()) == 1
        assert (await sessions.find(folder)).folder == str(folder)
        await sessions.stop(s.name)
        assert await sessions.list_sessions() == []

    asyncio.run(run())


def test_double_tap_and_name_clash(tmp_path: Path):
    """Two starts at once give one session; folders whose names map to the same tmux name both start."""
    a, b = tmp_path / "a.b", tmp_path / "a_b"
    a.mkdir(), b.mkdir()

    async def run():
        s1, s2 = await asyncio.gather(sessions.start(a, URL_CMD), sessions.start(a, URL_CMD))
        assert s1.name == s2.name and len(await sessions.list_sessions()) == 1
        s3 = await sessions.start(b, URL_CMD)
        assert s3.name != s1.name and (await sessions.find(b)).name == s3.name

    asyncio.run(run())


def test_nasty_folder_names(tmp_path: Path):
    """tmux runs #(…) in a -c path and splits args ending in ';': neither may happen."""
    for name in ("a#(touch PWNED)b", "ends;", "tab\there", "$(touch PWNED2) 'q'"):
        folder = tmp_path / name
        folder.mkdir()

        async def run():
            s = await sessions.start(folder, URL_CMD)
            assert await sessions.wait_for_url(s.name, 10)
            assert (await sessions.find(folder)).name == s.name
            await sessions.stop(s.name)

        asyncio.run(run())
    assert not list(tmp_path.rglob("PWNED*")) and not list(Path.cwd().glob("PWNED*"))


def test_start_replaces_dead_session(tmp_path: Path):
    async def run():
        dead = await sessions.start(tmp_path, ["false"])
        assert await sessions.wait_for_url(dead.name, 5) is None and (await sessions.find(tmp_path)).dead
        s = await sessions.start(tmp_path, URL_CMD)
        assert s.name == dead.name and await sessions.wait_for_url(s.name, 10)
        assert [x.dead for x in await sessions.list_sessions()] == [False]

    asyncio.run(run())


def test_wait_for_url_gives_up(tmp_path: Path):
    async def run():
        s = await sessions.start(tmp_path, ["sleep", "60"])
        t0 = asyncio.get_running_loop().time()
        assert await sessions.wait_for_url(s.name, 1) is None
        assert asyncio.get_running_loop().time() - t0 < 3
        await sessions._tmux("kill-session", "-t", f"={s.name}")
        assert await sessions.wait_for_url(s.name, 10) is None      # session gone: returns at once
        assert asyncio.get_running_loop().time() - t0 < 5

    asyncio.run(run())


def test_stop_sigterms_what_ignores_ctrl_c_and_hup(tmp_path: Path, monkeypatch):
    """An MCP server that ignores Ctrl-C and SIGHUP must not outlive stop()."""
    monkeypatch.setattr(sessions, "GRACE", 2.0)
    stubborn = ["sh", "-c", "echo https://claude.ai/code/x; (trap '' INT HUP; exec sleep 300) & sleep 300"]

    async def run():
        s = await sessions.start(tmp_path, stubborn)
        await sessions.wait_for_url(s.name, 10)
        _, pid = await sessions._tmux("display-message", "-p", "-t", f"={s.name}:", "#{pane_pid}")
        tree = sessions._descendants(int(pid))
        assert tree, "expected child processes"
        await sessions.stop(s.name)
        assert [p for p in tree if Path(f"/proc/{p}").exists()] == []

    asyncio.run(run())


def test_stop_lets_main_process_finish_shutdown(tmp_path: Path):
    """claude marks its chats offline only after its children exit: stop() must
    not kill the tmux session (SIGHUP) before the main process is done."""
    done = tmp_path / "shutdown-finished"
    slow = ["sh", "-c", f"trap 'sleep 3; touch \"{done}\"; exit 0' INT; echo https://claude.ai/code/x; "
                        "while :; do sleep 0.1; done"]

    async def run():
        s = await sessions.start(tmp_path, slow)
        await sessions.wait_for_url(s.name, 10)
        await sessions.stop(s.name)
        assert done.exists()
        assert await sessions.list_sessions() == []

    asyncio.run(run())


def test_stop_dead_session_signals_nothing(tmp_path: Path, monkeypatch):
    """A dead pane's pid may since belong to another process: never signal it."""
    monkeypatch.setattr(sessions.os, "kill", lambda *a: pytest.fail("signalled a dead session's pid"))

    async def run():
        s = await sessions.start(tmp_path, ["false"])
        await sessions.wait_for_url(s.name, 5)
        await sessions.stop(s.name)
        assert await sessions.list_sessions() == []

    asyncio.run(run())


def test_an_ended_process_that_nobody_collected_is_gone():
    ended = subprocess.Popen(["true"])
    os.waitid(os.P_PID, ended.pid, os.WEXITED | os.WNOWAIT)                   # it has ended, its entry is still there
    assert Path(f"/proc/{ended.pid}").exists() and sessions._started(ended.pid) is None
    ended.wait()
    assert sessions._started(os.getpid())


def test_login_shell_env_matches_terminal_not_bot(monkeypatch):
    """claude must get the user's terminal env (login shell PATH etc.), never the bot's secrets."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "leak-me")
    monkeypatch.delenv("SHELL", raising=False)  # falls back to the passwd login shell
    out = subprocess.run(sessions.in_login_shell(["sh", "-c", 'echo "[$TELEGRAM_BOT_TOKEN]|$1|$PATH"', "_", "a b"]),
                         capture_output=True, text=True, timeout=60).stdout.strip().splitlines()[-1]
    token, arg, path = out.split("|")
    assert token == "[]" and arg == "a b"
    for tool in ("npx", "claude", "python3"):  # npx lives in nvm's dir: only the rc files add it
        assert shutil.which(tool, path=path), f"{tool} not on login PATH {path}"
    if Path("/snap/bin").is_dir():
        assert "/snap/bin" in path.split(":")


def test_tmux_server_never_gets_bot_secrets(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "leak-me")

    async def run():
        await sessions.start(tmp_path, URL_CMD)
        _, env = await sessions._tmux("show-environment", "-g")
        assert "TELEGRAM_BOT_TOKEN" not in env

    asyncio.run(run())


def test_stop_through_login_shell(tmp_path: Path):
    """Ctrl-C must reach claude through the login-shell wrapper and stop() must wait for it."""
    done = tmp_path / "shutdown-finished"
    slow = ["sh", "-c", f"trap 'sleep 2; touch \"{done}\"; exit 0' INT; echo https://claude.ai/code/x; "
                        "while :; do sleep 0.1; done"]

    async def run():
        s = await sessions.start(tmp_path, sessions.in_login_shell(slow))
        assert await sessions.wait_for_url(s.name, 30)
        await sessions.stop(s.name)
        assert done.exists()
        assert await sessions.list_sessions() == []

    asyncio.run(run())


def test_wait_for_url_stops_when_claude_exits(tmp_path: Path):
    """claude exiting early (bad flag, auth, untrusted answered no): don't wait 30 s, and the pane shows why."""
    failing = ["sh", "-c", "echo 'Error: Workspace not trusted.'; exit 1"]

    async def run():
        s = await sessions.start(tmp_path, failing)
        t0 = asyncio.get_running_loop().time()
        assert await sessions.wait_for_url(s.name, 10) is None
        assert asyncio.get_running_loop().time() - t0 < 5
        assert (await sessions.find(tmp_path)).dead
        assert "Workspace not trusted" in await sessions.output(s.name)
        # the error is on row 1 and "Pane is dead" on row 50: tail must skip the blank rows between
        assert "Workspace not trusted" in await sessions.tail(s.name, 5)

    asyncio.run(run())


TRUST_PROMPT_CMD = ["sh", "-c", "printf 'Trust %s? [y/N] ' \"$PWD\"; read a; [ \"$a\" = y ] || exit 1; "
                                 "echo 'Continue at https://claude.ai/code?environment=env_T'; sleep 60"]


def test_wait_for_url_answers_remote_control_trust_prompt(tmp_path: Path):
    """claude ≥2.1.294 remote-control asks `Trust <dir>? [y/N]` in an untrusted folder instead of
    exiting: tapping the folder is the consent, so answer y instead of hanging 30 s at the prompt."""
    async def run():
        s = await sessions.start(tmp_path, TRUST_PROMPT_CMD)
        assert await sessions.wait_for_url(s.name, 10) == "https://claude.ai/code?environment=env_T"

    asyncio.run(run())


# claude 2.1.339's two pickers for a chat started under another login, as the bot's journal captured them
# (cursor starts on Exit, then on Go Back; arrows stop at the ends, they do not wrap)
OWNER_DIALOG_TUI = ["bash", "-c", r"""
s=1; i=0
draw() { clear; echo '❯ Stop this here'; echo '▔▔▔▔▔▔▔▔'
  if [ $s = 1 ]; then echo '  This session belongs to another account'; echo '  Started as    another account'
    echo '  Logged in as  me@x.com'; o=('Exit Claude Code' 'Change login' 'Copy to me@x.com and continue')
  else echo '  Copy this session to me@x.com?'
    echo '  Continuing this conversation in a new account shares its history, including the files that Claude read, with that account.'
    o=('Continue' 'Go Back'); fi
  for k in "${!o[@]}"; do p=' '; [ $k = $i ] && p='❯'; echo "  $p ${o[$k]}    "; done
  [ $s = 1 ] && echo '  Enter to confirm · Esc to exit' || echo '  Enter to confirm · Esc to cancel'; }
draw
while IFS= read -rsn1 c; do
  if [ "$c" = $'\e' ]; then read -rsn2 r
    [ "$r" = '[A' ] && [ $i -gt 0 ] && i=$((i - 1)); [ "$r" = '[B' ] && [ $i -lt $((${#o[@]} - 1)) ] && i=$((i + 1))
  elif [ -z "$c" ]; then
    if [ $s = 1 ]; then [ $i = 2 ] || exit 1; s=2; i=1
    elif [ $i = 0 ]; then echo '/remote-control is active · https://claude.ai/code/session_COPY'; sleep 60
    else s=1; i=0; fi
  fi; draw
done"""]


def test_wait_for_url_copies_a_chat_from_another_account(tmp_path: Path):
    """A chat started under another login asks which account to use, then to confirm the copy: the bot
    picks "Copy to <current login> and continue", then Continue (never Exit, Change login or Go Back)."""
    async def run():
        s = await sessions.start(tmp_path, OWNER_DIALOG_TUI, interactive=True)
        assert await sessions.wait_for_url(s.name, 10, sessions.RC_URL_RE) == "https://claude.ai/code/session_COPY"

    asyncio.run(run())


def test_picker_key_on_the_real_screens():
    confirm = ["▔▔▔▔", "  Copy this session to a@b.com?", ("  Continuing this conversation in a new account "
               "shares its history, including the files that Claude read, with that account."),
               "    Continue    ", "  ❯ Go Back                                   ", "  Enter to confirm · Esc to cancel"]
    assert sessions.picker_key(confirm) == "Up"
    assert sessions.picker_key(confirm[:3] + ["  ❯ Continue", "    Go Back"] + confirm[-1:]) == "Enter"
    owner = ["❯ Stop this here", "  This session belongs to another account", "  Started as    another account",
             "  Logged in as  a@b.com", "  ❯ Exit Claude Code", "    Change login",
             "    Copy to a@b.com and continue", "  Enter to confirm · Esc to exit"]
    assert sessions.picker_key(owner) == "Down"
    assert sessions.picker_key(owner + ["❯ "]) is None              # footer not last: a redrawn chat, hands off
    assert sessions.picker_key(owner[:4] + ["  ❯ Exit", "    Change login"] + owner[-1:]) is None  # no copy option


def test_wait_for_url_never_types_into_a_redrawn_chat(tmp_path: Path):
    """A resumed chat may quote the trust prompt in its history: only a prompt on the last line is answered."""
    tui = ["sh", "-c", "echo 'Trust /x? [y/N]'; echo '> '; read a; echo got:$a; sleep 60"]

    async def run():
        s = await sessions.start(tmp_path, tui, interactive=True)
        assert await sessions.wait_for_url(s.name, 2, sessions.RC_URL_RE) is None
        assert "got:" not in await sessions.output(s.name)

    asyncio.run(run())


def test_bot_start_through_trust_prompt_reports_link(tmp_path: Path, monkeypatch):
    """New session end to end in the bot: trust prompt answered, link reported; no link → the pane is shown."""
    import bot
    monkeypatch.setattr(sessions, "trust", lambda folder: None)
    monkeypatch.setattr(sessions, "in_login_shell", lambda cmd: cmd)
    monkeypatch.setenv("CLAUDE_CMD", shlex.join(TRUST_PROMPT_CMD))
    stuck = tmp_path / "stuck"
    stuck.mkdir()

    async def run():
        msg = FakeMsg()
        await bot.start_and_report(msg, PCS[0], str(tmp_path))
        assert msg.sent[-1].startswith("✅ Started") and "env_T" in msg.sent[-1]
        monkeypatch.setenv("CLAUDE_CMD", shlex.join(["sh", "-c", "echo 'Connecting… stuck here'; sleep 60"]))
        monkeypatch.setattr(agent, "URL_WAIT", 1)
        await bot.start_and_report(msg, PCS[0], str(stuck))
        assert "No link" in msg.sent[-1] and "stuck here" in msg.sent[-1]

    asyncio.run(run())


def test_trust_keeps_rest_of_config(tmp_path: Path):
    cfg = tmp_path / ".claude.json"
    cfg.write_text(json.dumps({"x": 1, "projects": {"/a": {"allowedTools": ["y"]}}}))
    cfg.chmod(0o600)
    sessions.trust(Path("/a"), cfg)
    sessions.trust(Path("/b"), cfg)
    data = json.loads(cfg.read_text())
    assert data["x"] == 1 and data["projects"]["/a"] == {"allowedTools": ["y"], "hasTrustDialogAccepted": True}
    assert data["projects"]["/b"] == {"hasTrustDialogAccepted": True}
    assert cfg.stat().st_mode & 0o777 == 0o600
    before = cfg.stat().st_mtime_ns
    sessions.trust(Path("/a"), cfg)                  # already trusted: file not rewritten
    assert cfg.stat().st_mtime_ns == before


def test_trust_concurrent_taps(tmp_path: Path):
    """Two folders tapped at once (bot threads, same pid) must both end up trusted."""
    cfg = tmp_path / ".claude.json"
    cfg.write_text(json.dumps({"big": "x" * 2_000_000}))
    errors = []

    def go(p):
        try:
            sessions.trust(Path(p), cfg)
        except Exception as e:  # noqa: BLE001 — collected and asserted below
            errors.append(e)

    threads = [threading.Thread(target=go, args=(f"/p{i}",)) for i in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []
    assert not list(tmp_path.glob("*.tmp"))


def test_trust_missing_or_broken_config(tmp_path: Path):
    cfg = tmp_path / ".claude.json"
    sessions.trust(Path("/a"), cfg)                  # no config yet: created, private
    assert json.loads(cfg.read_text())["projects"]["/a"]["hasTrustDialogAccepted"] is True
    assert cfg.stat().st_mode & 0o777 == 0o600
    cfg.write_text("{ not json")                     # never overwrite a file we can't parse
    with pytest.raises(RuntimeError):
        sessions.trust(Path("/b"), cfg, retries=2)
    assert cfg.read_text() == "{ not json"


# --- bot.py handlers, with fake Telegram objects (no network) ---

class FakeMsg:
    def __init__(self, text=""):
        self.text, self.sent, self.markups = text, [], []

    async def reply_text(self, text, **kw):
        self.sent.append(text)
        self.markups.append(kw.get("reply_markup"))
        return self

    reply_html = reply_text

    async def reply_chat_action(self, action):
        pass

    async def edit_text(self, text, **kw):
        self.sent.append(text)
        self.markups.append(kw.get("reply_markup"))


def fake_update(user_id, text="", data=None):
    msg = FakeMsg(text)
    answers = []

    async def answer(*a, **kw):
        answers.append(a)

    async def edit_message_text(text, **kw):
        await msg.edit_text(text, **kw)

    q = SimpleNamespace(data=data, message=msg, answer=answer, edit_message_text=edit_message_text) if data else None
    upd = SimpleNamespace(effective_user=SimpleNamespace(id=user_id, username="u"), callback_query=q,
                          effective_message=msg, message=msg)
    return upd, msg, answers


def test_bot_denies_strangers(monkeypatch):
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    monkeypatch.setattr("ui.DENY_TEXT", "nope")
    upd, msg, _ = fake_update(2, "📂 Projects")
    asyncio.run(bot.on_text(upd, SimpleNamespace(chat_data={})))
    assert msg.sent == ["nope"]
    upd, msg, answers = fake_update(2, data="x:rc-anything")
    asyncio.run(bot.on_button(upd, SimpleNamespace(chat_data={})))
    assert answers == [("nope",)] and msg.sent == []


def test_bot_old_list_button_opens_its_own_project(tmp_path: Path, monkeypatch):
    """A button on an older list must open the project it shows, not one from a newer search."""
    import bot
    for n in ("alpha", "beta", "foo1", "foo2"):
        (tmp_path / n).mkdir()
    monkeypatch.setenv("PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setattr("ui.ALLOWED", {1})
    opened = []

    async def fake_open(update, ctx, pc, folder):
        opened.append(Path(folder["path"]).name)

    monkeypatch.setattr(bot, "choose", fake_open)
    ctx = SimpleNamespace(chat_data={})
    _, first = bot.projects_markup(PCS[0], {"root": str(tmp_path), "names": list_projects(tmp_path)}, 0, ctx)
    bot.projects_markup(PCS[0], {"root": str(tmp_path), "names": ["foo1", "foo2"]}, 0, ctx)   # a later search
    alpha_btn = first.inline_keyboard[0][0].callback_data
    asyncio.run(bot.on_button(fake_update(1, data=alpha_btn)[0], ctx))
    assert opened == ["alpha"]
    upd, msg, _ = fake_update(1, data="o:999:0")                        # forgotten list
    asyncio.run(bot.on_button(upd, ctx))
    assert "out of date" in msg.sent[0] and opened == ["alpha"]


def test_bot_home_button_opens_claude_in_home(monkeypatch):
    """🏠 starts Claude in ~, like the desktop terminal icon; it sits in the menu next to 📂 Projects."""
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    opened = []

    async def fake_open(update, ctx, pc, folder):
        opened.append(folder["path"])

    monkeypatch.setattr(bot, "choose", fake_open)
    assert bot.HOME in [b.text for b in bot.menu(PCS[0]).keyboard[0]]
    asyncio.run(bot.on_text(fake_update(1, bot.HOME)[0], SimpleNamespace(chat_data={"pc": 0})))
    assert opened == [str(Path.home())]


def test_bot_rejects_unknown_session_names(monkeypatch):
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    for data in ("x:", "s:", "x:rc-nope"):
        upd, msg, _ = fake_update(1, data=data)
        asyncio.run(bot.on_button(upd, SimpleNamespace(chat_data={})))
        assert "gone" in msg.sent[0]


# --- resume: past chats + the New / Resume flow ---

def write_chat(projects: Path, folder: Path, sid: str, entries: list[dict], mtime: float) -> None:
    d = history.project_dir(folder, projects)
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{sid}.jsonl"
    f.write_text("".join(json.dumps(e, separators=(",", ":")) + "\n" for e in entries))  # compact, like claude
    os.utime(f, (mtime, mtime))


def prompt(folder: Path, content, **kw) -> dict:
    return {"type": "user", "cwd": str(folder), "message": {"role": "user", "content": content}, **kw}


def test_list_chats_titles_order_and_filters(tmp_path: Path):
    projects, folder = tmp_path / "projects", Path("/work/my proj")
    write_chat(projects, folder, "old", [prompt(folder, "fix   the\nbug")], 100)
    write_chat(projects, folder, "titled", [
        prompt(folder, "<command-name>/model</command-name>"),                    # command wrapper: skipped
        prompt(folder, [{"type": "text", "text": "first real prompt"}]),
        {"type": "ai-title", "aiTitle": "AI title"},
        {"type": "custom-title", "customTitle": "old name"},
        {"type": "custom-title", "customTitle": "My rename"},                       # latest rename wins
    ], 300)
    write_chat(projects, folder, "ai", [prompt(folder, "hello"), {"type": "ai-title", "aiTitle": "AI title"}], 200)
    write_chat(projects, folder, "stub", [{"type": "ai-title", "aiTitle": "no prompt"}], 400)   # nothing typed
    write_chat(projects, folder, "meta", [prompt(folder, "hidden", isMeta=True)], 500)
    write_chat(projects, folder, "other", [prompt(Path("/work/my-proj"), "same dir name")], 600)  # encoding clash
    (history.project_dir(folder, projects) / "broken.jsonl").write_text('{"type":"user","cwd":')
    chats = history.list_chats(folder, projects=projects)
    assert [(c.id, c.title) for c in chats] == [("titled", "My rename"), ("ai", "AI title"), ("old", "fix the bug")]
    assert [c.id for c in history.list_chats(folder, limit=2, projects=projects)] == ["titled", "ai"]
    assert history.list_chats(Path("/nowhere"), projects=projects) == []


def test_resume_cmd_keeps_flags_drops_remote_control_subcommand(monkeypatch):
    monkeypatch.setenv("CLAUDE_CMD", "claude remote-control --spawn same-dir --permission-mode bypassPermissions")
    assert agent.resume_cmd("abc", "My Proj") == ["claude", "--permission-mode", "bypassPermissions",
                                                  "--resume", "abc", "--remote-control=My Proj"]
    monkeypatch.setenv("CLAUDE_CMD", "claude remote-control --spawn=worktree")
    assert agent.resume_cmd("abc", "p") == ["claude", "--resume", "abc", "--remote-control=p"]


def buttons(markup) -> list:
    return [b for row in markup.inline_keyboard for b in row]


def test_bot_new_or_resume_flow(tmp_path: Path, monkeypatch):
    """Tap a folder → New / Resume; Resume → past chats by title (paged); tap one → resumed there."""
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    folder = tmp_path / "proj"
    folder.mkdir()
    chat_page = 8
    chats = [history.Chat(f"id{i}", f"chat {i}", 0) for i in range(chat_page + 2)]
    monkeypatch.setattr(agent, "list_chats", lambda f: chats if f == folder else [])
    opened = []

    async def fake_open(update, pc, path, chat=None):
        opened.append((path, chat and chat["id"]))

    monkeypatch.setattr(bot, "open_project", fake_open)
    ctx = SimpleNamespace(chat_data={})

    def tap(data):
        upd, msg, _ = fake_update(1, data=data)
        asyncio.run(bot.on_button(upd, ctx))
        return msg

    upd, msg, _ = fake_update(1)
    asyncio.run(bot.choose(upd, ctx, PCS[0], {"path": str(folder), "running": False}))
    new_btn, resume_btn = buttons(msg.markups[0])
    assert "New" in new_btn.text and "Resume" in resume_btn.text and opened == []

    tap(new_btn.callback_data)
    assert opened == [(str(folder), None)]

    msg = tap(resume_btn.callback_data)
    assert f"{len(chats)} past chats" in msg.sent[0]
    page1 = buttons(msg.markups[0])
    assert [b.text.split(" · ")[0] for b in page1[:chat_page]] == [f"chat {i}" for i in range(chat_page)]
    nxt = next(b for b in page1 if b.text == "▶")
    page2 = buttons(tap(nxt.callback_data).markups[0])
    assert page2[0].text.startswith(f"chat {chat_page}")
    tap(page2[1].callback_data)
    assert opened[-1] == (str(folder), f"id{chat_page + 1}")
    assert all(len(b.callback_data.encode()) <= 64 for b in page1 + page2)

    for stale in ("n:999", "r:999", "c:999:0", "rp:999:0", page2[1].callback_data.rsplit(":", 1)[0] + ":99"):
        assert "out of date" in tap(stale).sent[0]
    assert len(opened) == 2


def test_bot_resume_with_no_past_chats_offers_new(tmp_path: Path, monkeypatch):
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    monkeypatch.setattr(agent, "list_chats", lambda f: [])
    ctx = SimpleNamespace(chat_data={})
    fid = bot.remember(ctx, "folders", (PCS[0], str(tmp_path)))
    upd, msg, _ = fake_update(1, data=f"r:{fid}")
    asyncio.run(bot.on_button(upd, ctx))
    assert "No past chats" in msg.sent[0] and buttons(msg.markups[0])[0].callback_data == f"n:{fid}"


def test_bot_running_folder_skips_the_question(tmp_path: Path, monkeypatch):
    """One session per folder: if it is running, tapping it just reports it (Output / Stop)."""
    import bot
    monkeypatch.setenv("PROJECTS_ROOT", str(tmp_path))
    proj = tmp_path / "proj"
    proj.mkdir()
    opened = []

    async def fake_open(update, pc, path, chat=None):
        opened.append(path)

    monkeypatch.setattr(bot, "open_project", fake_open)

    async def run():
        await sessions.start(proj, URL_CMD)
        upd, msg, _ = fake_update(1)
        await bot.choose(upd, SimpleNamespace(chat_data={}), PCS[0], await PCS[0].call("folder", name="proj"))
        return msg

    msg = asyncio.run(run())
    assert opened == [str(proj)] and msg.sent == []


def test_resumed_chat_link_ignores_links_in_redrawn_history(tmp_path: Path):
    """claude --resume redraws the old chat first: a claude.ai/code link quoted in it is not the live one."""
    tui = ["sh", "-c", "echo 'you: see https://claude.ai/code/session_OLD'; sleep 1; "
                       "echo '/remote-control is active · Continue here, or at https://claude.ai/code/session_LIVE'; "
                       "sleep 60"]

    async def run():
        s = await sessions.start(tmp_path, tui, interactive=True)
        assert await sessions.wait_for_url(s.name, 10, sessions.RC_URL_RE) == "https://claude.ai/code/session_LIVE"

    asyncio.run(run())


def test_stop_interactive_needs_two_ctrl_c(tmp_path: Path, monkeypatch):
    """The claude TUI (resumed chats) only arms on the 1st Ctrl-C: stop() must send a 2nd,
    not sit out GRACE and SIGTERM it."""
    monkeypatch.setattr(sessions, "GRACE", 10.0)
    tui = ["sh", "-c", "trap 'trap - INT' INT; echo https://claude.ai/code/x; while :; do sleep 0.1; done"]

    async def run():
        s = await sessions.start(tmp_path, tui, interactive=True)
        await sessions.wait_for_url(s.name, 10)
        t0 = asyncio.get_running_loop().time()
        await sessions.stop(s.name)
        assert asyncio.get_running_loop().time() - t0 < 5
        assert await sessions.list_sessions() == []

    asyncio.run(run())


# --- Face Guard: /guard, 🛡 menu button, fg:* callbacks (fake daemon, no network) ---

GUARD_ST = {"state": "locked", "reason": "no face <seen>", "since": 1760000000, "override_until": 0,
            "camera": {"status": "ok"}, "faces": [{"name": "ajay", "score": 0.91}, {"name": None, "score": 0.3}]}


def fake_daemon(monkeypatch, status=None, fail=None):
    """face_guard.call replaced by a recorder; fail = reason string -> the daemon is 'unreachable'."""
    import face_guard
    calls = []

    async def call(method, path):
        calls.append((method, path))
        if fail:
            raise face_guard.Unreachable(fail)
        return dict(status or GUARD_ST)

    monkeypatch.setattr(face_guard, "call", call)
    return calls


def test_guard_denies_strangers(monkeypatch):
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    monkeypatch.setattr("ui.DENY_TEXT", "nope")
    calls = fake_daemon(monkeypatch)
    upd, msg, _ = fake_update(2, "/guard")
    asyncio.run(bot.cmd_guard(upd, SimpleNamespace(chat_data={})))
    assert msg.sent == ["nope"]
    for data in ("fg:unlock", "fg:lock", "fg:status"):
        upd, msg, answers = fake_update(2, data=data)
        asyncio.run(bot.on_guard_button(upd, SimpleNamespace(chat_data={})))
        assert answers == [("nope",)] and msg.sent == []
    assert calls == []                                                  # nothing reached the daemon


def test_guard_command_and_menu_button_show_status(monkeypatch):
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    calls = fake_daemon(monkeypatch)
    assert bot.GUARD in [b.text for row in bot.menu(PCS[0]).keyboard for b in row]
    upd, msg, _ = fake_update(1, "/guard")
    asyncio.run(bot.cmd_guard(upd, SimpleNamespace(chat_data={})))
    upd2, msg2, _ = fake_update(1, bot.GUARD)
    asyncio.run(bot.on_text(upd2, SimpleNamespace(chat_data={})))
    assert calls == [("GET", "/api/status")] * 2
    for m in (msg, msg2):
        text = m.sent[0]
        assert "locked" in text and "no face &lt;seen&gt;" in text and "camera: ok" in text
        assert "2025-10-09" in text or "2025-10-10" in text             # since, as local time
        assert "ajay (0.91)" in text and "unknown (0.30)" in text
        assert [b.callback_data for b in buttons(m.markups[0])] == ["fg:lock", "fg:unlock", "fg:status"]


def test_guard_lock_unlock_buttons_call_api_then_show_fresh_status(monkeypatch):
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    paused = dict(GUARD_ST, state="paused", override_until=1760003600)
    for data, status, path, word in (("fg:lock", GUARD_ST, "/api/lock", "Lock"),
                                     ("fg:unlock", paused, "/api/unlock", "Unlock")):
        calls = fake_daemon(monkeypatch, status)
        upd, msg, answers = fake_update(1, data=data)
        asyncio.run(bot.on_guard_button(upd, SimpleNamespace(chat_data={})))
        assert calls == [("POST", path), ("GET", "/api/status")] and answers == [()]
        assert word in msg.sent[0] and "camera: ok" in msg.sent[0]
        assert [b.callback_data for b in buttons(msg.markups[0])] == ["fg:lock", "fg:unlock", "fg:status"]
    assert "paused until" in msg.sent[0]


def test_guard_refresh_only_reads_and_tolerates_unchanged_text(monkeypatch):
    from telegram.error import BadRequest
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    calls = fake_daemon(monkeypatch)
    upd, msg, _ = fake_update(1, data="fg:status")

    async def not_modified(*a, **kw):
        raise BadRequest("Message is not modified: exactly the same")

    monkeypatch.setattr(msg, "edit_text", not_modified)
    asyncio.run(bot.on_guard_button(upd, SimpleNamespace(chat_data={})))   # Refresh twice in a row: no error
    assert calls == [("GET", "/api/status")] and msg.sent == []


def test_guard_photo_alert_gets_a_new_status_message(monkeypatch):
    """The daemon's photo alert has no text to edit: answer with a fresh status message instead."""
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    fake_daemon(monkeypatch)
    upd, msg, _ = fake_update(1, data="fg:unlock")
    msg.photo = (object(),)

    async def no_edit(*a, **kw):
        raise AssertionError("edit_text on a photo message")

    monkeypatch.setattr(msg, "edit_text", no_edit)
    asyncio.run(bot.on_guard_button(upd, SimpleNamespace(chat_data={})))
    assert "camera: ok" in msg.sent[0] and "Unlock" in msg.sent[0]


def test_guard_daemon_unreachable_is_one_line_reply(monkeypatch):
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    fake_daemon(monkeypatch, fail="All connection attempts failed")
    line = "Face Guard daemon unreachable: All connection attempts failed"
    upd, msg, _ = fake_update(1, "/guard")
    asyncio.run(bot.cmd_guard(upd, SimpleNamespace(chat_data={})))
    assert msg.sent == [line]
    upd, msg, answers = fake_update(1, data="fg:lock")
    asyncio.run(bot.on_guard_button(upd, SimpleNamespace(chat_data={})))
    assert msg.sent == [line] and answers == [()]


def test_guard_learning_buttons_approve_or_forget_the_view_then_drop_the_buttons(monkeypatch):
    """The daemon's 'Is this you?' photo carries fg:ok:<id> / fg:no:<id>."""
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    for data, call, word in (("fg:ok:0123456789ab", ("POST", "/api/learning/items/0123456789ab/approve"), "Learned"),
                             ("fg:no:0123456789ab", ("DELETE", "/api/learning/items/0123456789ab"), "Forgotten")):
        calls = fake_daemon(monkeypatch, {"ok": True})
        upd, msg, answers = fake_update(1, data=data)
        cleared = []

        async def clear(**kw):
            cleared.append(kw)

        upd.callback_query.edit_message_reply_markup = clear
        asyncio.run(bot.on_guard_button(upd, SimpleNamespace(chat_data={})))
        assert calls == [call] and answers == [()] and word in msg.sent[0] and cleared == [{"reply_markup": None}]
    for bad in ("fg:ok:../../api/lock", "fg:no:0123456789AB", "fg:ok:"):   # never build a path from junk
        calls = fake_daemon(monkeypatch)
        upd, msg, _ = fake_update(1, data=bad)
        asyncio.run(bot.on_guard_button(upd, SimpleNamespace(chat_data={})))
        assert calls == [] and msg.sent == []


def test_guard_learning_button_reports_the_daemon_refusal(monkeypatch):
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    fake_daemon(monkeypatch, fail="not waiting for approval (HTTP 409)")
    upd, msg, _ = fake_update(1, data="fg:ok:0123456789ab")
    asyncio.run(bot.on_guard_button(upd, SimpleNamespace(chat_data={})))
    assert msg.sent == ["⚠️ Face Guard: not waiting for approval (HTTP 409)"]


def test_face_guard_call_sends_header_and_maps_failures(monkeypatch):
    import httpx
    import face_guard
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, req.url.path, req.headers.get("x-face-guard")))
        if req.url.path == "/api/lock":
            return httpx.Response(409, json={"error": "disarmed"})
        if req.url.path == "/api/unlock":
            return httpx.Response(200, text="<html>not json</html>")
        return httpx.Response(200, json={"state": "locked"})

    real = httpx.AsyncClient
    monkeypatch.setattr(face_guard.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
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


# --- 🔑 Account: switch the Claude login from Telegram ---

GOOD_CODE = "-good_code#state.0123456789"  # leading '-': must be typed as text, not read as a tmux flag

FAKE_CLAUDE = f"""#!/bin/sh
case "$1 $2" in
  "auth login")
    echo "browser=$BROWSER"
    echo "If the browser didn't open, visit: https://claude.com/cai/oauth/authorize?code=true&login_hint=$4"
    printf 'Paste code here if prompted > '
    read code
    [ "$code" = '{GOOD_CODE}' ] || {{ echo "OAuth error: invalid code"; exit 1; }}
    echo "Login successful." ;;
  "auth status") echo "Email: new@example.com" ;;
esac
"""


def test_account_login_against_fake_claude(tmp_path: Path, monkeypatch):
    """Real tmux + login shell: link out, code pasted at the prompt, exit status decides ok / failed."""
    import account
    fake = tmp_path / "claude"
    fake.write_text(FAKE_CLAUDE)
    fake.chmod(0o755)
    monkeypatch.setattr(account, "CLAUDE", str(fake))

    async def run():
        assert await account.submit(GOOD_CODE) == "gone"                 # nothing started yet
        url = await account.start("new+x@example.com")
        assert url.startswith("https://claude.com/cai/oauth/authorize?") and "login_hint=new+x@example.com" in url
        while "Paste code here" not in await sessions.output(account.NAME):  # he needs minutes for the page, a test does not
            await asyncio.sleep(0.05)
        assert await account.submit(GOOD_CODE) == "ok"
        shown = await account.screen()
        assert "Email: new@example.com" in shown and "browser=true" in shown and "oauth/authorize" not in shown
        assert await sessions.list_sessions() == []                       # never listed as a project session
        assert await account.start("new@example.com")                     # replaces the finished one
        assert await account.submit("bad_code_0123456789abcdef") == "failed"
        assert "invalid code" in await account.screen()

    asyncio.run(run())


def test_bot_account_switch_flow(monkeypatch):
    import account
    import bot
    monkeypatch.setattr("ui.ALLOWED", {1})
    monkeypatch.setattr(account, "current", lambda: "old@example.com (Max)")
    started, pasted, stopped = [], [], []

    async def fake_start(email):
        started.append(email)
        return "https://claude.com/cai/oauth/authorize?x=1"

    async def fake_submit(code):
        pasted.append(code)
        return "ok"

    async def fake_screen(lines=12):
        return "Email: new@example.com"

    async def fake_list():
        return [sessions.Session("rc-a", "/a", False)]

    async def fake_stop(name):
        stopped.append(name)

    monkeypatch.setattr(account, "start", fake_start)
    monkeypatch.setattr(account, "submit", fake_submit)
    monkeypatch.setattr(account, "screen", fake_screen)
    monkeypatch.setattr(sessions, "list_sessions", fake_list)
    monkeypatch.setattr(sessions, "stop", fake_stop)
    ctx = SimpleNamespace(chat_data={"pc": 0})

    def text(t):
        upd, msg, _ = fake_update(1, t)
        asyncio.run(bot.on_text(upd, ctx))
        return msg

    assert bot.ACCOUNT in [b.text for row in bot.menu(PCS[0]).keyboard for b in row]
    msg = text(bot.ACCOUNT)
    assert "old@example.com (Max)" in msg.sent[0] and [b.callback_data for b in buttons(msg.markups[0])] == ["acct:switch:0"]
    asyncio.run(bot.on_button(fake_update(1, data="acct:switch:0")[0], ctx))
    assert ctx.chat_data["login"] == ("email", 0)
    assert "not an email" in text("hello there").sent[0] and started == []
    msg = text("new@example.com")
    assert started == ["new@example.com"] and "Open the Claude login" in msg.sent[-1] and ctx.chat_data["login"] == ("code", 0)
    assert "doesn't look like the code" in text("12 34").sent[0] and pasted == []
    msg = text(GOOD_CODE)
    assert pasted == [GOOD_CODE] and "is logged in" in msg.sent[-1] and "login" not in ctx.chat_data
    stop_old = buttons(msg.markups[-1])[0]
    asyncio.run(bot.on_button(fake_update(1, data=stop_old.callback_data)[0], ctx))
    assert stopped == ["rc-a"]
    ctx.chat_data["login"] = ("code", 0)                                  # a menu tap cancels a pending switch
    text(bot.RUNNING)
    assert "login" not in ctx.chat_data and pasted == [GOOD_CODE]
