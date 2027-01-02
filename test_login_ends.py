"""How a login on the PC ends, and which login a code is for: what tmux and claude 2.1.358 really answer (24 December 2026)."""
import asyncio
from pathlib import Path

import pytest

import account
import github
import login_pane
import sessions
from test_accounts import FAKE_CLAUDE, GOOD_CODE, fake, prompted

# claude 2.1.358: one long word without a name in place of code_challenge and state
SHORT = "https://claude.ai/oauth/authorize?z-{}&login_hint=nobody%40example.com"
FIRST, SECOND = (SHORT.format(letter * 43) for letter in "ab")


def test_a_login_that_is_not_there_is_over_while_a_session_runs(tmp_path: Path):
    """tmux gives no error then, only empty fields. After a restart of the PC the chat still remembers the step."""
    async def run():
        await sessions.start(tmp_path, ["sleep", "60"])
        with pytest.raises(LookupError):
            await login_pane.outcome(account.NAME)
        assert await account.submit(GOOD_CODE, timeout=2) == "gone"
        assert await github.result("AB12-CD34", timeout=2) == "gone"

    asyncio.run(run())


def test_an_end_that_tmux_notes_between_two_looks_is_not_called_failed(monkeypatch):
    """First the pane is dead without a status; until the program is looked up, tmux has collected it and noted how it ended."""
    answers = ["1,,999999999", "1,0,999999999"]                               # no such program any more

    async def tmux(*args):
        return 0, answers.pop(0) if len(answers) > 1 else answers[0]

    monkeypatch.setattr(sessions, "_tmux", tmux)
    assert asyncio.run(login_pane.outcome("auth-login")) == "0"


def test_a_login_that_a_signal_ended_has_no_code(tmp_path: Path):
    async def run():
        async with login_pane.alone("auth-login"):
            await login_pane.begin("auth-login", "kill -KILL $$")
        for _ in range(100):
            if (how := await login_pane.outcome("auth-login")) is not None:
                break
            await asyncio.sleep(0.05)
        assert how not in (None, "0")

    asyncio.run(run())


def test_the_short_links_of_claude_tell_two_logins_apart():
    assert account.state_of(FIRST) and account.state_of(FIRST) != account.state_of(SECOND)
    assert account.state_of(FIRST) == account.state_of(SHORT.format("a" * 43)) and account.state_of(FIRST) not in ("", "z-")
    assert account.state_of("https://claude.ai/oauth/authorize?code=true&state=xyz&z-" + "a" * 43) == "xyz"     # a state counts first
    assert account.state_of("https://claude.ai/oauth/authorize?z-abc") == ""                                    # cut off: says nothing
    seen = account.state_of(FIRST)
    assert account.outdated("code#state", seen, f"visit: {SECOND}\nPaste code here")
    assert not account.outdated("code#state", seen, f"visit: {FIRST}\nPaste code here")
    assert not account.outdated("code#state", seen, f"visit: {FIRST[:60]}")


def test_what_is_kept_of_a_short_link_does_not_open_the_page():
    """The step is written into a file, and the link never is."""
    assert len(account.state_of(FIRST)) <= 16


def test_a_code_of_a_replaced_login_leaves_the_newer_one_alone(tmp_path: Path, monkeypatch):
    """As claude does it now: a code that it does not take ends the login that waits."""
    fake(tmp_path, monkeypatch, account, "claude", FAKE_CLAUDE.replace(
        "https://claude.com/cai/oauth/authorize?code=true&login_hint=$4", "https://claude.ai/oauth/authorize?z-$$$(printf %038d 0)&login_hint=$4"))

    async def begin(email: str) -> str:
        url = await account.start(email)
        await prompted()
        return account.state_of(url)

    async def run():
        first, second = await begin("first@example.com"), await begin("second@example.com")
        assert await account.submit("code_of_the_first_login#its-state", first, timeout=5) == "gone"
        assert await account.submit(GOOD_CODE, second, timeout=10) == "ok"

    asyncio.run(run())


FAKE_GH = """#!/bin/sh
echo "$*|$BROWSER|$GH_PROMPT_DISABLED|$(readlink /proc/self/fd/0)" >> {notes}
[ "$2" = login ] || exit 0
echo "First copy your one-time code: AB12-$(printf %04d $(wc -l < {notes}))"
while [ ! -e {entered} ]; do sleep 0.05; done
"""


def test_how_gh_is_asked_and_that_an_older_code_never_gets_the_newer_ones_answer(tmp_path: Path, monkeypatch):
    """The keyring is locked after a restart, a question at the prompt would wait for ever, and git uses the login afterwards."""
    notes, entered = tmp_path / "notes", tmp_path / "entered"
    fake(tmp_path, monkeypatch, github, "gh", FAKE_GH.format(notes=notes, entered=entered))
    monkeypatch.delenv("GITHUB_SCOPES", raising=False)

    async def run():
        first, second = await github.start(), await github.start()
        assert (first, second) == ("AB12-0001", "AB12-0002")
        assert await github.result(second, timeout=1) == "pending"
        entered.touch()
        assert await github.result(second, timeout=10) == "ok"
        assert await github.result(first, timeout=2) == "gone"            # his first page must not say that it worked

    asyncio.run(run())
    login = "auth login --hostname github.com --git-protocol https --web --insecure-storage --scopes workflow|true|1|/dev/null"
    *logins, last = notes.read_text().splitlines()
    assert logins == [login, login] and last.startswith("auth setup-git --hostname github.com|")


def test_a_login_whose_git_setup_fails_says_which_of_the_two_failed(tmp_path: Path, monkeypatch):
    """He is logged in then: "the login did not work" alone would not be true."""
    fake(tmp_path, monkeypatch, github, "gh",
         '#!/bin/sh\n[ "$2" = login ] || { echo "failed to run git: exit status 4"; exit 1; }\necho "one-time code: AB12-CD34"\n')

    async def run():
        assert await github.result(await github.start(), timeout=10) == "failed"
        screen = await github.screen()
        assert github.GIT_NOT_SET in screen and "exit status 4" in screen

    asyncio.run(run())


@pytest.mark.parametrize("email", [5, ["a@b.in"]])
def test_an_account_of_another_kind_is_still_a_text(tmp_path: Path, email):
    import json
    config = tmp_path / ".claude.json"
    config.write_text(json.dumps({"oauthAccount": {"emailAddress": email}}))
    assert isinstance(account.current(config), str)
