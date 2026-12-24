"""Folder listing/validation + real tmux session lifecycle (a fake command stands in for claude). conftest.py gives every
test a tmux server of its own."""
import asyncio
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

import agent
import history
import sessions
from projects import list_projects, resolve_project

URL_CMD = ["sh", "-c", "echo 'Open: https://claude.ai/code/session_TEST.'; sleep 60"]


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


def test_the_name_of_a_folder_cannot_forge_a_session(tmp_path: Path):
    """tmux prints it as it is, tabs and line breaks too: here it looks like the row of a session `rc-other` in /srv."""
    forging, plain = tmp_path / "a\nrc-other\t" / "srv\t0\nz", tmp_path / "plain"
    forging.mkdir(parents=True), plain.mkdir()

    async def run():
        for folder in (forging, plain):
            await sessions.start(folder, URL_CMD)
        assert {(s.name, s.folder, s.dead) for s in await sessions.list_sessions()} == {
            ("rc-srv_0_z", str(forging), False), ("rc-plain", str(plain), False)}
        assert (await sessions.find(forging)).name == "rc-srv_0_z"

    asyncio.run(run())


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


def test_wait_for_url_turns_remote_control_on_in_the_copy(tmp_path: Path):
    """claude 2.1.356: small letters in the footer, and the copy opens without Remote Control."""
    script = OWNER_DIALOG_TUI[2].replace("Enter to confirm", "enter to confirm").replace(
        "echo '/remote-control is active · https://claude.ai/code/session_COPY'; sleep 60",
        "clear; echo 'Copied to me@x.com.'; echo '❯ '; echo '  bypass permissions on'; read -r a; "
        "[ \"$a\" = /remote-control ] && ANSWER; sleep 60")  # with a name behind it claude sends the name as a message
    line = "echo '/remote-control is active · https://claude.ai/code/session_ON'"
    window = ("{ echo '  This session is available in the Claude mobile app and at https://claude.ai/code/session_ON.'; "
              "echo '  ❯ Continue'; echo '  enter to select · esc to close'; read -rsn1 c; [ \"$c\" = $'\\e' ] && echo closed; }")

    async def run(folder: Path, answer: str):
        folder.mkdir()
        s = await sessions.start(folder, ["bash", "-c", script.replace("ANSWER", answer)], interactive=True)
        assert await sessions.wait_for_url(s.name, 20, sessions.RC_URL_RE) == "https://claude.ai/code/session_ON"
        await asyncio.sleep(0.5)
        return await sessions.output(s.name)

    async def both():
        out = await asyncio.gather(run(tmp_path / "line", line), run(tmp_path / "window", window))
        assert "closed" in out[1]  # the window is shut, so that his next message reaches the chat

    asyncio.run(both())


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
    # 2.1.356 writes the footer in small letters and has a fourth option (23 December 2026)
    newer = owner[:-1] + ["    Continue, and don't ask again for a@b.com → c@d.com", "  enter to confirm · esc to exit"]
    assert sessions.picker_key(newer) == "Down"
    assert sessions.picker_key(confirm[:-1] + ["  enter to confirm · esc to cancel"]) == "Up"


def test_wait_for_url_never_types_into_a_redrawn_chat(tmp_path: Path):
    """A resumed chat may quote the trust prompt in its history: only a prompt on the last line is answered."""
    tui = ["sh", "-c", "echo 'Trust /x? [y/N]'; echo '> '; read a; echo got:$a; sleep 60"]

    async def run():
        s = await sessions.start(tmp_path, tui, interactive=True)
        assert await sessions.wait_for_url(s.name, 2, sessions.RC_URL_RE) is None
        assert "got:" not in await sessions.output(s.name)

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


# --- resume: past chats ---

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


# --- Claude login: `claude auth login` in its own tmux pane ---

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


@pytest.mark.parametrize("mark, replaced, result", [
    ("own", False, "ok"),       # the usual login
    ("own", True, "ok"),        # another login was begun since, and the code is one of that
    ("other", False, "ok"),     # nobody has seen that claude's page gives the state back: a wrong guess must never lock him out
    ("other", True, "gone"),    # a code of the login that was replaced would end the one that waits now
])
def test_only_a_code_of_a_replaced_login_is_not_typed(tmp_path: Path, monkeypatch, mark, replaced, result):
    import account
    fake = tmp_path / "claude"              # it takes a code with any state
    fake.write_text(FAKE_CLAUDE.replace("login_hint=$4", "login_hint=$4&state=state.$4")
                    .replace(f"""[ "$code" = '{GOOD_CODE}' ]""", 'case "$code" in -good_code#*) ;; *) false ;; esac'))
    fake.chmod(0o755)
    monkeypatch.setattr(account, "CLAUDE", str(fake))

    async def begin(email: str) -> str:
        url = await account.start(email)
        while "Paste code here" not in await sessions.output(account.NAME):
            await asyncio.sleep(0.05)
        return account.state_of(url)

    async def run():
        seen = await begin("first@example.com")
        waiting = await begin("second@example.com") if replaced else seen
        assert seen == "state.first@example.com"
        code = f"-good_code#{waiting if mark == 'own' else 'state.first@example.com' if replaced else 'something-else'}"
        assert await account.submit(code, seen) == result
        if result == "gone":
            assert "good_code" not in await sessions.output(account.NAME)
            assert await account.submit(f"-good_code#{waiting}", waiting) == "ok"            # it waits as before

    asyncio.run(run())


def test_when_a_login_counts_as_replaced():
    from account import outdated
    link = "https://claude.com/cai/oauth/authorize?code=true&code_challenge=x&state="
    assert outdated("code#abc", "abc", f"visit: {link}xyz\nPaste code here") and outdated("code#abc", "abc", f"{link}abc\n{link}xyz")
    for code, seen, shown in (("code#abc", None, f"{link}xyz"), ("code#abc", "", f"{link}xyz"),        # nobody knows what he had seen
                              ("code", "abc", f"{link}xyz"), ("code#abc", "abc", "no link any more"), ("code#abc", "abc", link[:-7]),
                              ("code#other", "abc", f"{link}ab"), ("code#other", "ab", f"{link}abc")):  # a link that a screen has cut off
        assert not outdated(code, seen, shown), (code, seen, shown)
