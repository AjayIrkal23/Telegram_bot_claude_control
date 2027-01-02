"""The logins of Claude and GitHub from the app (contracts 21), against the fake `claude` and `gh`: from the first tap to the
end, broken off, taken over by the chat, and what of them is written down."""
# ruff: noqa: F811 - `home` is a fixture: pytest finds it by the name of the argument
import asyncio
import functools
import json
import logging
import time

import pytest
from test_agent_core_world import eventually

import account
from vpc.agent.claude import logins
from vpc.agent.context import VpcError
from vpc.tests.data.claude.world import desk, do, ended, home, opened, refused, topic  # noqa: F401

WHO = "new+x@example.com"


def scenario(work):
    @functools.wraps(work)
    def test(home, caplog):  # noqa: F811
        caplog.set_level(logging.DEBUG)

        async def run():
            async with desk(home) as w:
                w.log = caplog
                await work(w, home)
        asyncio.run(run())
    del test.__wrapped__
    return test


def code(n: int) -> str:
    """The code that the n-th login of the fake takes. It begins with a dash: typed as text, never read as an option."""
    return f"-good-code-{n}-abcdef#state-{n}-0123456789"


def nowhere(w, *secrets: str):
    """None of these stands in the audit log, in a job or in a line of the agent's log."""
    kept = json.dumps([w.root.lines(), list(w.app.jobs.all.values())]) + w.log.text
    assert w.root.lines() and not [one for one in secrets if one in kept]


async def begin(w, n: int, email: str = WHO) -> str:
    link = (await do(w, "claude.login", email=email))["url"]
    assert link == f"https://claude.com/cai/oauth/authorize?code=true&login_hint={email}&state=state-{n}-0123456789"
    await eventually(lambda: "Paste code here" in screen(w), 5)
    return link


def screen(w) -> str:
    return w.home.tmux("capture-pane", "-p", "-J", "-t", "=auth-login:", "-S", "-200")


@scenario
async def test_another_account_from_the_first_tap_to_the_end(w, home):
    w.home = home
    (home.path / ".claude.json").write_text('{"oauthAccount": {"emailAddress": "old@example.com", "planDisplayName": "Max"}}')
    home.set("gh-user", "octo\n")
    assert await do(w, "claude.account") == {"claude": "old@example.com (Max)", "github": "octo"}
    await opened(w, "GO_UDP")
    link = await begin(w, 1)
    assert (await do(w, "claude.account"))["claude"] == "old@example.com (Max)"       # the old one holds until the end
    found = await do(w, "claude.login_code", text=f"  {code(1)}\n")
    assert set(found) == {"result", "screen", "at", "running"}
    assert (found["result"], found["running"]) == ("ok", 1) and abs(found["at"] - time.time()) < 10
    assert "Login successful." in found["screen"] and "good-code" not in found["screen"] and link not in found["screen"]
    assert (await do(w, "claude.account"))["claude"] == f"{WHO} (Max)"
    assert (await topic(w, "claude"))["rows"][0]["label"] == "GO_UDP"                 # a login is no session, and ends none
    job = await ended(w, await do(w, "claude.stop_older", before=found["at"]))
    assert job["rows"] == [{"stopped": 1}]
    nowhere(w, code(1), "good-code", "state-1", link, "oauth/authorize")


@scenario
async def test_a_wrong_code_and_one_that_takes_longer(w, home):
    w.home = home
    await begin(w, 1)
    for wrong in ("GO_UDP", "a-code-without-its-second-part", "short#x", "two words of 20 letters#and more", ""):
        answer = await refused(w, "claude.login_code", text=wrong)
        assert (answer["code"], answer["msg"]) == ("bad_args", "That is not the code from the page."), wrong
    assert screen(w).count("Paste code here") == 1                                     # none of them was typed
    slow = "slow-code-0123456789#state-1-0123456789"
    before, logins.call = logins.call, functools.partial(_soon, logins.call)
    try:
        found = await do(w, "claude.login_code", text=slow)
    finally:
        logins.call = before
    assert found["result"] == "pending" and "One moment." in found["screen"] and "slow-code" not in found["screen"]
    failed = await do(w, "claude.login_code", text="bad-code-0123456789#state-1-0123456789")
    assert failed["result"] == "failed" and "invalid code" in failed["screen"] and "bad-code" not in failed["screen"]
    assert (await do(w, "claude.account"))["claude"] is None and not (home.path / ".claude.json").exists()
    assert (await do(w, "claude.login_code", text=code(1)))["result"] == "gone"        # it has ended, nothing waits any more
    nowhere(w, "slow-code", "bad-code", code(1), "state-1")


async def _soon(real, ctx, op, seconds=20, /, **args):
    """login_code waits half a minute for Claude; here the answer that it then gives comes at once."""
    if op != "login_code":
        return await real(ctx, op, seconds, **args)
    try:
        await real(ctx, op, 3, **args)
    except VpcError:
        pass
    return {"result": "pending", "screen": await real(ctx, "tail", session="auth-login", lines=12), "at": 1, "running": []}


@pytest.mark.parametrize("sent, replaced, result", [
    (code(1), False, "ok"),                                         # the usual login
    (code(2), True, "ok"),                                          # begun anew on his laptop, and the code is from that one
    ("-good-code-1-abcdef#not-the-state-of-the-link", False, "ok"),  # Claude judges it: a wrong guess must never lock him out
    (code(1), True, "gone"),                                        # it would end the login that waits on the laptop
])
def test_only_a_code_of_a_replaced_login_is_not_typed(home, sent, replaced, result):  # noqa: F811
    async def run():
        async with desk(home) as w:
            w.home = home
            home.set("mode", "any-state")
            await begin(w, 1)
            await w.b.close()                                       # he was on the sign-in page: a new connection, the same phone
            phone = await w.browser(unlocked=True)
            w.b = await w.browser(device="laptop", unlocked=True)
            if replaced:
                await begin(w, 2)
            answer = await phone.ask("req", 20, act="claude.login_code", args={"text": sent})
            assert answer["data"]["result"] == result
            if result == "gone":
                assert "good-code" not in screen(w)
                assert (await do(w, "claude.login_code", text=code(2)))["result"] == "ok"
    asyncio.run(run())


@scenario
async def test_the_chat_begins_another_login_in_between(w, home):
    """An old code must not end the login that waits in the chat now."""
    w.home = home
    await begin(w, 1)
    import account
    import sessions
    before, sessions.SOCKET = sessions.SOCKET, home.socket
    try:
        assert "state-2" in await account.start("chat@example.com")
        await eventually(lambda: "Paste code here" in screen(w), 5)
        assert (await do(w, "claude.login_code", text=code(1)))["result"] == "gone"
        assert "good-code" not in screen(w)
        assert await account.submit(code(2)) == "ok"                                   # the chat's own goes on to its end
    finally:
        sessions.SOCKET = before
    assert (await do(w, "claude.account"))["claude"] == "chat@example.com (Max)"


@scenario
async def test_a_login_that_he_breaks_off_changes_nothing(w, home):
    w.home = home
    kept = '{"oauthAccount": {"emailAddress": "old@example.com"}}'
    (home.path / ".claude.json").write_text(kept)
    home.set("gh-user", "octo\n")
    await begin(w, 1)
    await do(w, "github.login")
    await w.b.close()                                                                  # he closes the app, and that is all
    w.b = await w.browser(unlocked=True)
    assert await do(w, "claude.account") == {"claude": "old@example.com", "github": "octo"}
    assert (home.path / ".claude.json").read_text() == kept
    assert not [line for line in home.ran() + home.ran("gh-ran") if "logout" in line]


@scenario
async def test_no_page_and_no_code_come(w, home):
    home.set("mode", "dies")
    answer = await refused(w, "claude.login", email=WHO)
    assert (answer["code"], answer["msg"]) == ("failed", "Claude gave no sign-in page.") and "no network" in answer["extra"]["screen"]
    for wrong in ("ajay", "a@b", "a b@c.de", ""):
        answer = await refused(w, "claude.login", email=wrong)
        assert (answer["code"], answer["msg"]) == ("bad_args", "That is not an email address."), wrong
    home.set("gh-mode", "dies")
    answer = await refused(w, "github.login")
    assert answer["msg"] == "GitHub gave no code." and "error connecting" in answer["extra"]["screen"]


@scenario
async def test_github_from_the_first_tap_to_the_end(w, home):
    assert (await do(w, "claude.account"))["github"] == ""
    answer = await do(w, "github.login")
    assert answer == {"code": "AB12-0001", "url": "https://github.com/login/device"}
    waiting = asyncio.ensure_future(w.b.ask("req", 40, act="github.result", args={"code": "AB12-0001"}))
    await asyncio.sleep(0.7)
    assert not waiting.done()
    home.set("gh-entered", "ok")
    assert (await waiting)["data"] == {"state": "ok", "user": "octo", "screen": ""}
    assert (await do(w, "claude.account"))["github"] == "octo" and "auth setup-git" in " ".join(home.ran("gh-ran"))
    home.set("gh-entered", "no")
    second = (await do(w, "github.login"))["code"]
    failed = await do(w, "github.result", 40, code=second)
    assert failed["state"] == "failed" and "access_denied" in failed["screen"] and (await do(w, "claude.account"))["github"] == "octo"
    assert (await do(w, "github.result", code="AB12-0001"))["state"] == "gone"          # a newer one has taken its place
    for wrong in ("", "AB12", "ab12-0001", "$(x)-0001"):
        assert (await refused(w, "github.result", code=wrong))["code"] == "bad_args"
    nowhere(w, "AB12-0001", second)


@scenario
async def test_two_logins_begun_at_once_both_answer(w, home):
    """A double tap, or the phone and the laptop: the second takes the place of the first, and neither is refused."""
    second = await w.browser(device="laptop", unlocked=True)
    for act, args in (("claude.login", {"email": WHO}), ("github.login", {})):
        answers = await asyncio.gather(w.b.ask("req", 60, act=act, args=args), second.ask("req", 60, act=act, args=args))
        assert [answer["ok"] for answer in answers] == [True, True], answers
        links = sorted(answer["data"].get("code") or answer["data"]["url"] for answer in answers)
        assert [link.partition("state=")[2] or link for link in links] == (
            ["state-1-0123456789", "state-2-0123456789"] if act == "claude.login" else ["AB12-0001", "AB12-0002"])


@scenario
async def test_the_logins_need_the_unlock(w, home):
    locked = await w.browser(device="laptop")
    for act, args in {"claude.account": {}, "claude.login": {"email": WHO}, "claude.login_code": {"text": code(1)}, "github.login": {},
                      "github.result": {"code": "AB12-0001"}}.items():
        assert (await locked.req(act, **args))["code"] == "locked", act
    assert home.sessions() == []


@pytest.mark.parametrize("line, stays", [
    ("Login successful.", True), (f"Paste code here > {code(1)}", False), ("  " + code(1)[:20], False), (code(1)[-14:] + " x", False),
    ("Email: new@example.com", True)])
def test_a_code_that_a_narrow_screen_broke(line, stays):
    assert account.without(f"above\n{line}\nbelow", code(1)) == ("above\n" + (f"{line}\n" if stays else "") + "below")


def test_an_error_does_not_say_the_code(monkeypatch):
    async def call(ctx, op, seconds=20, /, **args):
        raise VpcError("failed", f"can't type {args.get('code')}")
    monkeypatch.setattr(logins, "call", call)

    class App:
        pass

    class Ctx:
        app, device = App(), "phone"
    with pytest.raises(VpcError) as caught:
        asyncio.run(logins.login_code(Ctx(), {"text": code(1)}))
    assert caught.value.msg == "Claude did not take the code."
