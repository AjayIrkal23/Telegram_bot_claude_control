"""What the chat asks over ctl.sock for the web login and for the other PCs (contracts 9), the events that go to
app.peers (30.2) and the door's word about the CAA entry (4)."""
import asyncio

from test_agent_core_chat import chat
from test_agent_core_rootchanges import DOOR
from test_agent_core_world import World, eventually, in_world
from test_talk_area_world import on_pc

from vpc.agent.sockets import Open


@in_world()
async def test_not_me_login_off_and_forget(w):
    def admin(message):
        return {"done": "now"} if message["cmd"] == "not_me" else {"login_shut": True} if message["cmd"] == "deny_web" else True
    w.root.answers["admin"] = admin

    def last() -> dict:
        return {key: value for key, value in w.root.of("admin")[-1].items() if key not in ("id", "op")}

    assert await chat(w, "not_me", device="abc", round=3) == {"ok": {"done": "now"}}
    assert last() == {"cmd": "not_me", "device": "abc", "round": 3}
    for args in ({}, {"device": "", "round": None}):            # a key that the button did not have is left out
        assert await chat(w, "not_me", **args) == {"ok": {"done": "now"}}
        assert last() == {"cmd": "not_me"}
    await chat(w, "not_me", round="4")
    assert last() == {"cmd": "not_me", "round": 4}
    assert await chat(w, "login_off") == {"ok": True}
    assert last() == {"cmd": "login_off"}
    assert await chat(w, "forget", name="pc-girni.docketrun.in" + "x" * 60) == {"ok": True}
    assert await chat(w, "deny_web", req="r") == {"ok": {"login_shut": True}}
    asked = len(w.root.calls)
    for cmd, args in (("not_me", {"round": "no"}), ("not_me", {"device": 5}), ("forget", {}),
                      ("forget", {"name": "x" * 101}), ("login_set", {"user": "a", "password": "b"})):
        assert "error" in await chat(w, cmd, **args), (cmd, args)
    assert len(w.root.calls) == asked


class Peers:
    def __init__(self):
        self.said: list = []

    def reload(self):
        self.said.append("reload")

    def join(self, host):
        self.said.append(("join", host))

    async def leave(self, purge):
        self.said.append(("leave", purge))

    async def farewell(self, host):
        self.said.append(("farewell", host))

    def forgot(self, name):
        self.said.append(("forgot", name))


@in_world()
async def test_the_events_of_the_list_go_to_the_links(w):
    w.root.event("pcs")                                     # without the area nothing happens
    await asyncio.sleep(0.1)
    w.app.peers = Peers()
    w.root.event("pcs")
    w.root.event("join", host="pc-girni.docketrun.in")
    w.root.event("leave", purge=False)
    w.root.event("forget", name="girni", host="pc-girni.docketrun.in")
    await eventually(lambda: len(w.app.peers.said) == 5)
    assert sorted(map(str, w.app.peers.said)) == sorted(map(str, [
        "reload", ("join", "pc-girni.docketrun.in"), ("leave", False), ("farewell", "pc-girni.docketrun.in"),
        ("forgot", "girni")]))


@in_world()
async def test_busy_names_what_an_update_would_cut_off(w):
    assert await chat(w, "busy") == {"ok": {"rows": []}}
    book = w.app.transfers.book.rows
    for n, (way, more) in enumerate((("down", {}), ("down", {}), ("up", {}), ("down", {"peer": "girni"}),
                                     ("up", {"state": "done"}))):
        book[f"t{n}"] = {"id": f"t{n}", "dir": way, "name": "a", "state": "running", "parts": [], "started": 0,
                         "done": 0, "at": 0} | more
    w.root.event("job", id="j1", kind="pkg.apt.upgrade", title="Upgrade 3 packages", state="running")
    w.root.event("job", id="j2", kind="files.search", title="Search", state="running")
    await eventually(lambda: "j2" in w.app.jobs.all)
    b = await w.browser(unlocked=True)

    def socket(kind: str, **more) -> None:
        one = Open(kind, b.session, None)
        vars(one).update(more)
        w.app.sockets.open.add(one)

    socket("screen")
    socket("screen", paused=True)
    socket("term", sees="t1")
    socket("term")                                          # open, but he looks at something else
    socket("term", sees="r1", root=True)                    # a root terminal goes on
    assert (await chat(w, "busy"))["ok"]["rows"] == [
        "2 downloads", "1 upload", "1 copy", "Upgrade 3 packages", "the screen on Ajay's phone",
        "the terminal on Ajay's phone"]
    w.app.sockets.open.clear()
    book.clear()


@on_pc()
async def test_busy_names_a_conversation_with_the_room(pc):
    await pc.line()
    assert await chat(pc.w, "busy") == {"ok": {"rows": ["the talk on Ajay's phone"]}}


def test_the_door_says_whether_the_dns_names_this_pc(tmp_path, monkeypatch):
    door, log = tmp_path / "door.py", tmp_path / "door.log"
    door.write_text(DOOR.replace('print(\'{"links": 6}\', flush=True)',
                                 'print(\'{"caa": true}\\n{"links": 6}\', flush=True)'))
    door.chmod(0o755)
    monkeypatch.setenv("VPCT_DOOR", str(log))

    async def run():
        async with World(door_bin=str(door)) as w:
            await eventually(lambda: w.app.door.links == 6 and w.root.of("caa"))
            assert [call["caa"] for call in w.root.of("caa")] == [True]
            await w.root.stop()                             # a new vpc-root hears it again
            await eventually(lambda: not w.app.root.up)
            await w.root.start()
            await eventually(lambda: len(w.root.of("caa")) == 2, 10)
    asyncio.run(run())
