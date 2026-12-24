"""Projects, past chats and sessions of Claude in the app (contracts 10.3, 10.4, 21), through the real agent, the bot's real
program and a real tmux of the test's own."""
# ruff: noqa: F811 - `home` is a fixture: pytest finds it by the name of the argument
import asyncio
import time

import pytest
from test_agent_core_world import eventually

from vpc.agent.claude import running
from vpc.tests.data.claude.world import NASTY, desk, do, ended, home, key_of, opened, refused, topic  # noqa: F401

CHAT, OLDER = "0f3a1b2c-0000-4000-8000-000000000001", "0f3a1b2c-0000-4000-8000-000000000002"


def scenario(work):
    def test(home):  # noqa: F811
        async def run():
            async with desk(home) as w:
                await work(w, home)
        asyncio.run(run())
    test.__name__, test.__doc__ = work.__name__, work.__doc__
    return test


@scenario
async def test_the_projects_and_one_of_them(w, home):
    listing = await do(w, "claude.projects")
    assert listing == {"root": str(home.code), "names": sorted(["GO_UDP", "other", *NASTY], key=str.lower)}
    folder = home.code / "GO_UDP"
    home.chat(folder, OLDER, "the older one", 1_700_000_000)
    home.chat(folder, CHAT, "word " * 200, 1_766_000_000)
    found = await do(w, "claude.project", name="GO_UDP")
    assert set(found) == {"label", "folder", "session", "chats"}
    assert (found["label"], found["folder"], found["session"]) == ("GO_UDP", str(folder), None)
    first, second = found["chats"]
    assert first["id"] == CHAT and len(first["title"]) == 200 and first["mtime"] == 1_766_000_000
    assert second == {"id": OLDER, "title": "the older one", "mtime": 1_700_000_000}
    at_home = await do(w, "claude.project", name="")
    assert at_home == {"label": "Home folder", "folder": str(home.path), "session": None, "chats": []}


@scenario
async def test_only_names_of_the_list_and_no_command_in_them(w, home):
    for name in NASTY:
        row = await opened(w, name)
        assert row["state"] == "running" and row["url"].startswith("https://claude.ai/code?environment=env_")
    assert {line.partition("|")[0] for line in home.ran()} == {str(home.code / name) for name in NASTY}
    assert not list(home.path.rglob("hacked")) and len(home.sessions()) == len(NASTY)
    (home.path / "x").mkdir()
    for name in ("../x", "..", ".", "/etc", "GO_UDP/", "nothing", "CODE_FILES/GO_UDP", str(home.code / "GO_UDP")):
        for act in ("claude.project", "claude.open"):
            assert (await refused(w, act, name=name))["code"] == "not_found", name
    assert len(home.sessions()) == len(NASTY)


@scenario
async def test_from_the_first_tap_to_the_end(w, home):
    assert await topic(w, "claude") == {"rows": []}
    answer = await do(w, "claude.open", name="GO_UDP")
    job = await ended(w, answer)
    assert (job["kind"], job["state"], job["title"]) == ("claude.open", "done", "Start Claude in GO_UDP")
    row, = job["rows"]
    key = key_of("rc-GO_UDP")
    assert row == {"name": "GO_UDP", "chat": None, "key": key, "state": "running", "reused": False, "tail": "", "url": row["url"]}
    folder = str(home.code / "GO_UDP")
    assert home.ran() == [f"{folder}|remote-control --spawn same-dir --permission-mode bypassPermissions --name GO_UDP"]
    listed, = (await topic(w, "claude"))["rows"]
    assert listed == {"key": key, "label": "GO_UDP", "folder": folder, "dead": False, "stopping": False, "since": listed["since"], "url": row["url"]}
    session = await topic(w, "claude_session", key=key)
    assert session == listed | {"tail": session["tail"]}
    assert row["url"] in session["tail"] and abs(session["since"] - time.time()) < 60
    assert (await do(w, "claude.project", name="GO_UDP"))["session"] == session | {"tail": session["tail"]}

    stopping = await ended(w, await do(w, "claude.stop", key=key))
    assert (stopping["kind"], stopping["state"], stopping["title"]) == ("claude.stop", "done", "Stop Claude in GO_UDP")
    assert stopping["rows"] == [{"key": key}]
    assert await topic(w, "claude") == {"rows": []} and await topic(w, "claude_session", key=key) == {"gone": True}
    assert (await refused(w, "claude.stop", key=key))["code"] == "not_found"


@scenario
async def test_a_past_chat_goes_on_and_no_other_id_is_taken(w, home):
    folder = home.code / "GO_UDP"
    home.chat(folder, CHAT, "count the people", 1_766_000_000)
    home.chat(home.code / "other", OLDER, "of another project", 1_766_000_000)
    for wrong in (OLDER, "nothing", "--help", "../" + CHAT, ""):
        assert (await refused(w, "claude.open", name="GO_UDP", chat=wrong))["code"] == "not_found", wrong
    assert home.sessions() == [] and home.ran() == []
    row = await opened(w, "GO_UDP", CHAT)
    assert row["url"] == "https://claude.ai/code/session_RESUMED" and row["chat"] == CHAT
    assert home.ran() == [f"{folder}|--permission-mode bypassPermissions --resume {CHAT} --remote-control=GO_UDP"]


@scenario
async def test_a_session_that_runs_is_kept_and_nothing_is_typed_into_it(w, home):
    home.chat(home.code / "GO_UDP", CHAT, "count the people", 1_766_000_000)
    first = await opened(w, "GO_UDP")
    shown = home.tmux("capture-pane", "-p", "-t", "=rc-GO_UDP:")
    for chat in (None, CHAT):
        again = await opened(w, "GO_UDP", chat)
        assert again["reused"] and (again["key"], again["url"], again["state"]) == (first["key"], first["url"], "running")
    assert len(home.ran()) == 1 and home.tmux("capture-pane", "-p", "-t", "=rc-GO_UDP:") == shown


@scenario
async def test_two_taps_at_once_are_one_session_and_one_job(w, home):
    second = await w.browser(device="laptop", unlocked=True)
    first, other = await asyncio.gather(w.b.req("claude.open", name="GO_UDP"), second.req("claude.open", name="GO_UDP"))
    assert first["data"] == other["data"]
    await ended(w, first["data"])
    assert len(home.ran()) == 1 and home.sessions() == ["rc-GO_UDP"]
    key = key_of("rc-GO_UDP")
    first, other = await asyncio.gather(w.b.req("claude.stop", key=key), second.req("claude.stop", key=key))
    assert first["data"] == other["data"]
    await ended(w, first["data"])
    assert "ended by a key" not in home.tmux("list-sessions") and home.sessions() == []


@scenario
async def test_what_the_chat_does_is_seen_here(w, home):
    """The bot starts and stops with the same functions, in its own process."""
    import agent as program
    import sessions
    before, sessions.SOCKET = sessions.SOCKET, home.socket
    try:
        started = await program.open_chat(str(home.code / "other"))
        row, = (await topic(w, "claude"))["rows"]
        assert row["label"] == "other" and (await topic(w, "claude_session", key=row["key"]))["url"] == started["url"]
        assert (await opened(w, "other"))["reused"]
        home.set("slow", "")                                        # it needs two seconds after the Ctrl-C
        stopping = asyncio.create_task(program.stop([started["session"]]))
        await eventually(lambda: home.ran("keys"))
        row, = (await topic(w, "claude"))["rows"]
        assert row["stopping"] and (await topic(w, "claude_session", key=row["key"]))["stopping"] and not stopping.done()
        await ended(w, await do(w, "claude.stop", key=row["key"]))  # and a tap here joins it
        await stopping
        assert home.ran("keys") == ["x"] and await topic(w, "claude") == {"rows": []}
    finally:
        sessions.SOCKET = before


@scenario
async def test_a_start_that_fails_says_why(w, home):
    home.set("mode", "dies")
    job = await ended(w, await do(w, "claude.open", name="GO_UDP"))
    assert (job["state"], job["line"]) == ("failed", "Claude ended while it was starting.")
    row, = job["rows"]
    assert row["state"] == "exited" and row["url"] is None and "something is wrong with this folder" in row["tail"]
    listed, = (await topic(w, "claude"))["rows"]
    assert listed["dead"] and "something is wrong" in (await topic(w, "claude_session", key=row["key"]))["tail"]
    home.set("mode", None)                                          # "Try again" takes the place of the dead one
    assert (await opened(w, "GO_UDP"))["state"] == "running" and home.sessions() == ["rc-GO_UDP"]


@scenario
async def test_clear_takes_only_an_ended_one_off_the_list(w, home):
    row = await opened(w, "GO_UDP")
    answer = await refused(w, "claude.clear", key=row["key"])
    assert answer["code"] == "refused" and home.sessions() == ["rc-GO_UDP"]
    home.tmux("send-keys", "-t", "=rc-GO_UDP:", "C-c")
    await eventually(lambda: home.tmux("list-panes", "-a", "-F", "#{pane_dead}").strip() == "1")
    assert await do(w, "claude.clear", key=row["key"]) is None and home.sessions() == []
    assert await do(w, "claude.clear", key=row["key"]) is None      # it is off the list, whoever took it off


@scenario
async def test_without_a_link_it_runs_all_the_same(w, home, monkeypatch=None):
    """The program is ended by its time limit; what it has started stays, and says what stands on its screen."""
    home.set("mode", "silent")
    before, running.OPENS = running.OPENS, 3
    try:
        job = await ended(w, await do(w, "claude.open", name="GO_UDP"))
    finally:
        running.OPENS = before
    assert job["state"] == "failed" and job["line"] == "Claude on mercy did not answer within 3 s."
    row, = job["rows"]
    assert row == {"name": "GO_UDP", "chat": None, "state": "starting"}
    session = await topic(w, "claude_session", key=key_of("rc-GO_UDP"))
    assert not session["dead"] and session["url"] is None and "Connecting, this takes a while" in session["tail"]


@scenario
async def test_the_sessions_of_the_old_account(w, home):
    await opened(w, "GO_UDP")
    switched = int(time.time())
    await asyncio.sleep(1.1)
    await opened(w, "other")
    assert (await refused(w, "claude.stop_older", before=int(time.time()) + 3600))["code"] == "bad_args"
    job = await ended(w, await do(w, "claude.stop_older", before=switched))
    assert job["state"] == "done" and job["rows"] == [{"stopped": 1}] and home.sessions() == ["rc-other"]


@scenario
async def test_nothing_without_the_unlock_and_no_other_session_of_that_server(w, home):
    await opened(w, "GO_UDP")
    home.tmux("new-session", "-d", "-s", "auth-login", "sleep", "60")
    assert len((await topic(w, "claude"))["rows"]) == 1
    hidden = key_of("auth-login")
    assert await topic(w, "claude_session", key=hidden) == {"gone": True}
    assert (await refused(w, "claude.stop", key=hidden))["code"] == "not_found" and "auth-login" in home.sessions()
    answer = await w.b.ask("sub", topic="claude_session", args={"key": 5})
    assert (await w.b.until(lambda m: m["t"] == "res" and m["id"] == answer["id"] and not m["ok"]))["code"] == "bad_args"
    locked = await w.browser(device="laptop")
    for act, args in {"claude.projects": {}, "claude.project": {"name": ""}, "claude.open": {"name": ""}, "claude.stop": {"key": "x"},
                      "claude.clear": {"key": "x"}, "claude.stop_older": {"before": 1}}.items():
        assert (await locked.req(act, **args))["code"] == "locked", act
    for name in ("claude", "claude_session"):
        assert (await locked.ask("sub", topic=name, args={}))["code"] == "locked"


@scenario
async def test_what_changes_leaves_a_line_and_what_only_looks_none(w, home):
    await do(w, "claude.projects")
    await do(w, "claude.project", name="GO_UDP")
    row = await opened(w, "GO_UDP")
    await ended(w, await do(w, "claude.stop", key=row["key"]))
    lines = [line["detail"] for line in w.root.lines() if line["ev"] == "use"]
    assert lines == [{"act": "claude.open", "args": {"name": "GO_UDP"}}, {"act": "claude.stop", "args": {"key": row["key"]}}]


@pytest.mark.parametrize("config, there", [({}, True), ({"bot": None}, False)])
def test_a_pc_without_a_bot_does_not_have_it(home, config, there):  # noqa: F811
    async def run():
        async with desk(home, **config) as w:
            assert w.b.ready["caps"]["claude"] is there
            if not there:
                assert (await refused(w, "claude.projects"))["code"] == "not_supported"
    asyncio.run(run())


def test_a_pc_without_claude_does_not_have_it_until_it_is_installed(home):  # noqa: F811
    program = home.path / ".local/bin/claude"
    kept = program.readlink()
    program.unlink()

    async def run():
        async with desk(home) as w:
            assert w.b.ready["caps"]["claude"] is False
            program.symlink_to(kept)
            assert (await w.browser(unlocked=True)).ready["caps"]["claude"] is True
    asyncio.run(run())
