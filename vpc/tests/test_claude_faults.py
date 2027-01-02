"""Claude in the app when something comes in between (contracts 21): two devices at cross purposes, an answer that never arrives,
names and titles that are no clean text, and the sign-in page as Claude links it today."""
# ruff: noqa: F811 - `home` is a fixture: pytest finds it by the name of the argument
import asyncio
import os

from test_agent_core_world import eventually

from vpc.agent.claude import logins, running
from vpc.tests.data.claude.world import do, ended, home, key_of, opened, refused, scenario, topic  # noqa: F401

CHAT = "0f3a1b2c-0000-4000-8000-000000000001"
CODE = "-good-code-1-abcdef#state-1-0123456789"
WHO = "new@example.com"
LINK = "https://claude.ai/oauth/authorize?z-{}&login_hint=new%40example.com"


def asks(home) -> bool:
    return "Paste code here" in home.tmux("capture-pane", "-p", "-J", "-t", "=auth-login:")


# sessions

@scenario
async def test_a_session_that_is_being_stopped_is_not_offered_as_running(w, home):
    """The laptop stops it, and the phone, whose list is a few seconds old, starts it. Its link would lead to a session that ends."""
    row = await opened(w, "GO_UDP")
    home.set("slow", "")                                            # it needs two seconds after the Ctrl-C
    stopping = await do(w, "claude.stop", key=row["key"])
    await eventually(lambda: home.ran("keys"))
    job = await ended(w, await do(w, "claude.open", name="GO_UDP"))
    assert (job["state"], job["line"]) == ("failed", "The session of GO_UDP is being stopped. Try again when it has ended.")
    assert (await ended(w, stopping))["state"] == "done" and home.sessions() == []
    assert (await opened(w, "GO_UDP"))["state"] == "running"


@scenario
async def test_a_start_that_he_stops_did_not_end_by_itself(w, home):
    """The program of the start may look while the ended session still stands there, and then it says "exited"."""
    home.set("mode", "silent")
    starting = await do(w, "claude.open", name="GO_UDP")
    job = w.app.jobs.all[starting["job"]]
    # a real start (systemd-run, Python, tmux): longer than the 5 s of `eventually`, and a job that ends says why
    await eventually(lambda: "rc-GO_UDP" in home.sessions() or job["state"] != "running", 20)
    assert "rc-GO_UDP" in home.sessions(), job
    real = running.call

    async def call(ctx, op, seconds=20, /, **args):
        found = await real(ctx, op, seconds, **args)
        return found | {"state": "exited"} if op == "open_chat" else found
    running.call = call                                             # the start asks the real one, and hears this answer
    try:
        await ended(w, await do(w, "claude.stop", key=key_of("rc-GO_UDP")))
        job = await ended(w, starting)
    finally:
        running.call = real
    assert (job["state"], job["line"], job["rows"][0]["state"]) == ("failed", "It was stopped while it was starting.", "stopped")


@scenario
async def test_look_again_at_a_resumed_chat_takes_no_link_out_of_its_conversation(w, home):
    """Its link is late, he leaves the page and comes back: the tap on "Look again" names the project and no chat."""
    home.chat(home.code / "GO_UDP", CHAT, "count the people", 1_766_000_000)
    home.set("mode", "late")
    before, running.OPENS = running.OPENS, 4
    try:
        await ended(w, await do(w, "claude.open", name="GO_UDP", chat=CHAT))
    finally:
        running.OPENS = before
    assert "session_OLD" in (await topic(w, "claude_session", key=key_of("rc-GO_UDP")))["tail"]
    looking = await do(w, "claude.open", name="GO_UDP")
    await asyncio.sleep(2)
    home.set("online", "")
    row, = (await ended(w, looking))["rows"]
    assert (row["url"], row["reused"]) == ("https://claude.ai/code/session_RESUMED", True) and len(home.ran()) == 1


@scenario
async def test_half_a_character_in_a_title_does_not_take_the_chats_away(w, home):
    """Claude cuts titles without looking, also through the middle of an emoji. JSON takes that, UTF-8 does not."""
    home.chat(home.code / "GO_UDP", CHAT, "count \U0001f600 people \ud83d", 1_766_000_000)
    chat, = (await do(w, "claude.project", name="GO_UDP"))["chats"]
    assert chat == {"id": CHAT, "title": "count \U0001f600 people \ufffd", "mtime": 1_766_000_000}
    assert (await opened(w, "GO_UDP", CHAT))["state"] == "running"


@scenario
async def test_a_folder_of_the_list_that_cannot_be_used_says_why(w, home):
    """It stands in the list that he taps on, so "There is no such project" would be a lie."""
    os.mkdir(os.fsencode(str(home.code)) + b"/bad\xff")
    (home.path / "elsewhere").mkdir()
    (home.code / "link").symlink_to(home.path / "elsewhere")
    for name, why in {"bad\ufffd": "its name is not UTF-8", "link": "it is a link to a folder elsewhere"}.items():
        assert name in (await do(w, "claude.projects"))["names"]
        for act in ("claude.project", "claude.open"):
            answer = await refused(w, act, name=name)
            assert (answer["code"], answer["msg"]) == ("refused", f"Claude cannot start in this folder: {why}.")
    assert (await refused(w, "claude.open", name="other\ufffd"))["code"] == "not_found" and home.sessions() == []


# logins

@scenario
async def test_the_answer_to_a_good_code_is_lost_on_its_way(w, home):
    """His phone loses the network while Claude looks at the code. The login goes on, and the page still has the code: sent once
    more, it brings the answer that he missed, not "Another login took its place."""
    await do(w, "claude.login", email=WHO)
    await eventually(lambda: asks(home))
    await w.b.send(t="req", id=900, act="claude.login_code", args={"text": CODE})
    await eventually(lambda: w.b.session._running)
    await w.b.close()
    w.b = await w.browser(unlocked=True)
    first = await do(w, "claude.login_code", text=CODE)             # while the first one is still on its way
    assert first["result"] == "ok" and (await do(w, "claude.account"))["claude"] == f"{WHO} (Max)"
    assert await do(w, "claude.login_code", text=CODE) == first     # and after it has ended
    w.b = await w.browser(device="laptop", unlocked=True)
    assert (await do(w, "claude.login_code", text=CODE))["result"] == "gone"        # another device has begun none


@scenario
async def test_only_the_same_code_of_the_same_login_is_answered_from_memory(w, home):
    await do(w, "claude.login", email=WHO)
    await eventually(lambda: asks(home))
    failed = await do(w, "claude.login_code", text="bad-code-0123456789#state-1-0123456789")
    assert failed["result"] == "failed"
    assert await do(w, "claude.login_code", text="bad-code-0123456789#state-1-0123456789") == failed
    assert (await do(w, "claude.login_code", text=CODE))["result"] == "gone"
    second = CODE.replace("-1-", "-2-")
    for result in ("ok", "failed"):                                 # for a new login the "ok" of the one before says nothing
        await do(w, "claude.login", email=WHO)
        await eventually(lambda: asks(home))
        assert (await do(w, "claude.login_code", text=second))["result"] == result
    kept = repr([vars(one) for one in logins._begun[w.app].values()])
    assert "good-code" not in kept and "bad-code" not in kept       # what is remembered is not the code


@scenario
async def test_a_code_that_claude_is_still_busy_with_is_typed_again(w, home):
    """`pending` is no end, and the page says: send it again."""
    typed, real = [], logins.call

    async def call(ctx, op, seconds=20, /, **args):
        typed.append(args["code"])
        return {"result": "ok" if len(typed) == 3 else "pending", "screen": "", "at": 1, "running": []}
    logins.call = call
    try:
        assert [(await do(w, "claude.login_code", text=CODE))["result"] for _ in range(4)] == ["pending", "pending", "ok", "ok"]
    finally:
        logins.call = real
    assert typed == [CODE] * 3


@scenario
async def test_the_link_of_claude_2_1_358(w, home):
    """It is a hyperlink of the terminal, its address is encoded, and it has no `state`."""
    home.set("link", LINK.format("HlhUslujW0F4saVNts5TZ7jG8D83kJClI2zuiMRFu-w"))
    assert await do(w, "claude.login", email=WHO) == {"url": (home.fake / "link").read_text()}
    await eventually(lambda: asks(home))
    assert (await do(w, "claude.login_code", text=CODE))["result"] == "ok"
    assert (await topic(w, "claude")) == {"rows": []}


@scenario
async def test_an_old_code_does_not_end_a_newer_login_with_that_link(w, home):
    """He begins on the phone and then anew on the laptop. The code of the first page must not be typed into the second login."""
    laptop = await w.browser(device="laptop", unlocked=True)
    for browser, word in (w.b, "HlhUslujW0F4saVNts5TZ7jG8D83kJClI2zuiMRFu-w"), (laptop, "Qk3vJ0xYt9LmZ2aBcDeFgHiJkLmNoPqRsTuVwXyZ0_1"):
        home.set("link", LINK.format(word))
        assert (await browser.ask("req", 20, act="claude.login", args={"email": WHO}))["data"]["url"] == LINK.format(word)
        await eventually(lambda: asks(home))
    assert (await do(w, "claude.login_code", text=CODE))["result"] == "gone" and asks(home)
    answer = await laptop.ask("req", 20, act="claude.login_code", args={"text": CODE.replace("-1-", "-2-")})
    assert answer["data"]["result"] == "ok"
