"""The two logins on the PC itself: real tmux and a real login shell, a fake `claude` and a fake `gh`."""
import asyncio
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import account
import github
import sessions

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


def fake(tmp_path: Path, monkeypatch, module, name: str, text: str) -> Path:
    program = tmp_path / name
    program.write_text(text)
    program.chmod(0o755)
    monkeypatch.setattr(module, name.upper() if name == "gh" else "CLAUDE", str(program))
    return program


async def prompted() -> None:
    """He needs minutes for the page; a test does not."""
    while "Paste code here" not in await sessions.output(account.NAME):
        await asyncio.sleep(0.05)


def test_account_login_against_fake_claude(tmp_path: Path, monkeypatch):
    """Real tmux + login shell: link out, code pasted at the prompt, exit status decides ok / failed."""
    fake(tmp_path, monkeypatch, account, "claude", FAKE_CLAUDE)

    async def run():
        assert await account.submit(GOOD_CODE) == "gone"                 # nothing started yet
        url = await account.start("new+x@example.com")
        assert url.startswith("https://claude.com/cai/oauth/authorize?") and "login_hint=new+x@example.com" in url
        await prompted()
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
    fake(tmp_path, monkeypatch, account, "claude",                        # it takes a code with any state
         FAKE_CLAUDE.replace("login_hint=$4", "login_hint=$4&state=state.$4")
         .replace(f"""[ "$code" = '{GOOD_CODE}' ]""", 'case "$code" in -good_code#*) ;; *) false ;; esac'))

    async def begin(email: str) -> str:
        url = await account.start(email)
        await prompted()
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


def test_the_chat_and_the_app_begin_a_login_at_the_same_time(tmp_path: Path, monkeypatch):
    """The second ends the first and begins its own; neither gets an error of tmux about a name that is taken."""
    fake(tmp_path, monkeypatch, account, "claude", FAKE_CLAUDE)

    async def run():
        links = await asyncio.gather(account.start("a@example.com"), account.start("b@example.com"))
        assert all(links)
        await prompted()
        assert await account.submit(GOOD_CODE) == "ok"

    asyncio.run(run())


def test_two_codes_at_the_same_time_are_not_typed_into_one_another(tmp_path: Path, monkeypatch):
    fake(tmp_path, monkeypatch, account, "claude", FAKE_CLAUDE.replace("read code", "sleep 0.5; read code"))

    async def run():
        await account.start("a@example.com")
        await prompted()
        assert sorted(await asyncio.gather(account.submit(GOOD_CODE), account.submit(GOOD_CODE))) == ["gone", "ok"]

    asyncio.run(run())


def test_the_chat_and_the_app_begin_a_github_login_at_the_same_time(tmp_path: Path, monkeypatch):
    fake(tmp_path, monkeypatch, github, "gh", '#!/bin/sh\necho "First copy your one-time code: AB12-CD34"\nread x\n')

    async def run():
        assert await asyncio.gather(github.start(), github.start()) == ["AB12-CD34", "AB12-CD34"]

    asyncio.run(run())


def missed(monkeypatch, output: str) -> subprocess.Popen:
    """A tmux that has seen a pane close and not that its program ended, as 3.2a does now and then: the pane is dead and has no
    status until something makes tmux look after its programs."""
    ended = subprocess.Popen(["true"])
    os.waitid(os.P_PID, ended.pid, os.WEXITED | os.WNOWAIT)                   # ended, and left uncollected on purpose
    state = {"dead": "0", "status": ""}

    async def tmux(*args):
        if args[0] == "run-shell":
            ended.wait()
            state["status"] = "0"
        if args[0] == "send-keys" and args[-1] == "Enter":
            state["dead"] = "1"
        if args[0] == "display-message":
            shown = args[-1].replace("#{pane_dead_status}", state["status"]).replace("#{pane_dead}", state["dead"])
            return 0, shown.replace("#{pane_pid}", str(ended.pid)) + "\n"
        return 0, output if args[0] == "capture-pane" else ""

    monkeypatch.setattr(sessions, "_tmux", tmux)
    return ended


def test_a_login_that_went_well_is_not_called_failed_when_tmux_missed_the_end(monkeypatch):
    ended = missed(monkeypatch, "Login successful.")
    try:
        assert asyncio.run(account.submit(GOOD_CODE, timeout=3)) == "ok"
    finally:
        ended.wait()


def test_a_github_login_that_went_well_is_not_called_failed_when_tmux_missed_the_end(monkeypatch):
    ended = missed(monkeypatch, "one-time code: AB12-CD34")
    try:
        asyncio.run(sessions._tmux("send-keys", "Enter"))                      # he has entered the code: the program ends
        assert asyncio.run(github.result("AB12-CD34", timeout=3)) == "ok"
    finally:
        ended.wait()


def test_every_login_that_ends_well_says_so(tmp_path: Path, monkeypatch):
    """The real tmux, one login after the other."""
    fake(tmp_path, monkeypatch, account, "claude", FAKE_CLAUDE)

    async def run():
        results = []
        for _ in range(5):
            await account.start("a@example.com")
            await prompted()
            results.append(await account.submit(GOOD_CODE))
        assert results == ["ok"] * 5

    asyncio.run(run())


@pytest.mark.parametrize("text, says", [
    ("[]", "unknown (could not read ~/.claude.json)"), ('{"oauthAccount": "x"}', "unknown (could not read ~/.claude.json)"),
    ("{half", "unknown (could not read ~/.claude.json)"), ("{}", "nobody (logged out)"),
    ('{"oauthAccount": {"emailAddress": "a@b.in", "planDisplayName": "Max"}}', "a@b.in (Max)")])
def test_who_claude_is_logged_in_as(tmp_path: Path, text, says):
    config = tmp_path / ".claude.json"
    config.write_text(text)
    assert account.current(config) == says
    assert account.current(tmp_path / "none") == "nobody (logged out)"


def gh_of(tmp_path: Path, monkeypatch, script: str) -> None:
    """`script` as gh, in a folder that only a login has on its PATH (/snap/bin, for one), and none on the bot's."""
    import terminal_env
    (tmp_path / "snap").mkdir()
    (tmp_path / "snap" / "gh").write_text(f"#!/bin/sh\n{script}\n")
    (tmp_path / "snap" / "gh").chmod(0o755)
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "tmux").symlink_to(shutil.which("tmux"))     # conftest ends its tmux server with this PATH
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))                # and no gh of this PC is ever run
    monkeypatch.setattr(terminal_env, "base_path", lambda: f"{tmp_path}/snap:/usr/bin:/bin")


@pytest.mark.parametrize("script, user", [("echo octo", "octo"), ("exit 4", ""), ("echo 'HTTP 401' >&2; exit 1", ""),
                                          ("exit 1", None), ("sleep 5", None)])
def test_who_github_is_logged_in_as(tmp_path: Path, monkeypatch, script, user):
    gh_of(tmp_path, monkeypatch, script)
    assert asyncio.run(github.user(1)) == user


def test_a_gh_that_cannot_be_run_answers_nothing(tmp_path: Path, monkeypatch):
    gh_of(tmp_path, monkeypatch, "echo octo")
    (tmp_path / "snap" / "gh").write_bytes(b"\x00\x01 not a program")
    assert asyncio.run(github.user(2)) is None
