"""The desktop area as the app meets it: the real agent, a fake vpc-root, a browser and a fake PC. Every action and
topic of the package is called once and answers in the shape of contracts 10. Nothing of the real desktop is reached."""
import asyncio
from pathlib import Path

import pytest
from data.desktop.desktop import Desk, install
from test_agent_core_world import World, eventually

import face_guard
from vpc.agent import env as programs
from vpc.agent.areas import desktop, settings

GUARD = {"state": "locked", "reason": "nobody", "since": 1.0, "override_until": None, "camera": {"status": "ok"},
         "faces": [{"name": "ajay", "score": 0.9}]}
UNLOCKED = {"override_until": 5000.0}


RECORDED = Path(__file__).parent / "data" / "desktop" / "monitor.jsonl"


@pytest.fixture
def desk(tmp_path, monkeypatch):
    made = Desk(tmp_path)
    install(monkeypatch, made)

    async def guard(method, path):
        made.ran.append(["face_guard", method, path])
        return UNLOCKED if path == "/api/unlock" else GUARD
    monkeypatch.setattr(face_guard, "call", guard)
    started = []

    real = programs.start

    async def start(argv, env=None, **pipes):
        if argv[0] == "/usr/bin/python3":                     # the helpers that may run, checked by the fake PC
            return await real(argv, env, **pipes)
        started.append(list(argv))
        # the monitor of notifications is stood in for by what was recorded from a real one
        stands_in = ["sh", "-c", f"cat '{RECORDED}'; exec sleep 30"] if "monitor" in argv else ["true"]
        pipes.pop("limit", None)
        return await real(stands_in, None, **pipes)
    monkeypatch.setattr(programs, "start", start)
    made.started = started
    return made


def within(desk, body, **config):
    async def run():
        async with World(areas={"desktop": desktop, "settings": settings}, **config) as world:
            world.root.answers["read"] = lambda message: {"wanted": []}
            for act, args in (("guard.unlock", {}), ("sys.sharing", {"service": "rdp", "on": True})):
                world.root.acts[act] = {"allow": {"act": act, "args": args}}        # D: vpc-root lets the agent do it
            await body(world, await world.browser(unlocked=True))
    asyncio.run(run())


def test_every_action_of_the_package_answers(desk):
    async def body(world, b):
        for act, args in (("settings.list", {"panel": "mouse"}), ("settings.index", {}),
                          ("settings.set", {"id": "natural", "value": "true"}), ("settings.reset", {"id": "natural"}),
                          ("apps.icons", {"ids": ["org.gnome.Calculator.desktop"]}),
                          ("apps.launch", {"id": "org.gnome.Calculator.desktop"}),
                          ("apps.open", {"target": "https://example.org"}),
                          ("apps.autostart", {"id": "org.gnome.Calculator.desktop", "on": True}),
                          ("apps.default", {"type": "browser", "id": "firefox_firefox.desktop"}),
                          ("apps.permissions", {"id": "firefox_firefox.desktop"}),
                          ("apps.permission", {"app": "snap.firefox", "table": "devices", "id": "camera",
                                               "allow": False}),
                          ("windows.activate", {"id": 11}), ("windows.minimize", {"id": 11}),
                          ("clip.set", {"text": "-x héllo"}), ("clip.get", {}),
                          ("notify.send", {"title": "-a", "text": "hi"}), ("notify.forward", {"on": True}),
                          ("guard.lock", {}),
                          ("color.set", {"device": "/org/freedesktop/ColorManager/devices/one", "enabled": False}),
                          ("windows.close", {"id": 11})):
            desk.started.clear()
            answer = await b.req(act, **args)
            assert answer["ok"], f"{act}: {answer.get('code')} {answer.get('msg')}"
        unlock = await b.signed("guard.unlock")
        assert unlock["data"] == {"changed": True, "until": 5000.0}
        shared = await b.signed("sys.sharing", service="rdp", on=True)
        assert shared["ok"], shared
        assert ["grdctl", "rdp", "enable"] in desk.ran
        assert ["systemctl", "--user", "enable", "--now", "gnome-remote-desktop.service"] in desk.ran
        assert desk.clip == "-x héllo"
        assert ["notify-send", "-a", "Docketrun Assist", "--", "-a", "hi"] in desk.ran
    within(desk, body)


def test_every_topic_of_the_package_answers(desk):
    async def body(world, b):
        for topic in ("displays", "apps", "windows", "guard"):
            answer = await b.ask("sub", topic=topic, args={})
            assert answer["ok"], answer
        seen = {}
        while len(seen) < 4:
            event = await b.kind("ev")
            seen[event["id"]] = event["data"]
        displays, apps, windows, guard = (seen[number] for number in sorted(seen))
        assert {"serial", "monitors", "layout_mode", "night", "dnd", "settings_rev"} <= set(displays)
        assert [m["connector"] for m in displays["monitors"]] == ["DP-4", "HDMI-2", "HDMI-3"]
        assert displays["monitors"][0]["name"] == "Samsung" and displays["monitors"][0]["mode"].endswith("60.000")
        assert [r["id"] for r in apps["rows"]] == ["org.gnome.Calculator.desktop", "firefox_firefox.desktop"]
        assert apps["rows"][0] == {"id": "org.gnome.Calculator.desktop", "name": "Calculator", "running": True,
                                   "autostart": False}
        assert windows["rows"][0]["title"] == "a <b>doc</b>" and "reason" not in windows
        assert guard == {"state": "locked", "reason": "nobody", "since": 1.0, "paused_until": None, "camera": "ok",
                         "faces": [{"name": "ajay", "score": 0.9}]}
    within(desk, body)


def test_the_caps_say_what_is_here(desk):
    async def body(world, b):
        caps = await desktop.caps(world.app.ctx)
        assert caps == {"face_guard": True, "extension": True}
    within(desk, body)


def test_guard_unlock_answers_changed_only_when_it_was_locked(desk, monkeypatch):
    async def open_already(method, path):
        return {"override_until": 9.0} if path == "/api/unlock" else {"state": "unlocked"}
    monkeypatch.setattr(face_guard, "call", open_already)

    async def body(world, b):
        assert (await b.signed("guard.unlock"))["data"] == {"changed": False, "until": 9.0}
    within(desk, body)


def test_a_face_guard_that_does_not_answer_is_said(desk, monkeypatch):
    async def gone(method, path):
        raise face_guard.Unreachable("connection refused")
    monkeypatch.setattr(face_guard, "call", gone)
    desk.units["face-guard.service"] = "enabled"                # installed, but its daemon is down

    async def body(world, b):
        answer = await b.req("guard.lock")
        assert answer["code"] == "failed" and "does not answer" in answer["msg"]
    within(desk, body)


def test_a_pc_without_face_guard_has_none(desk, monkeypatch):
    async def gone(method, path):
        raise face_guard.Unreachable("connection refused")
    monkeypatch.setattr(face_guard, "call", gone)

    async def body(world, b):
        assert (await desktop.caps(world.app.ctx))["face_guard"] is False
        assert (await b.req("guard.lock"))["code"] == "not_supported"
    within(desk, body)


def test_what_is_not_there_is_refused_with_the_reason(desk):
    async def body(world, b):
        for act, args, code in (
                ("apps.launch", {"id": "nothing.desktop"}, "not_found"),
                ("apps.open", {"target": "javascript:alert(1)"}, "bad_args"),
                ("apps.open", {"target": "--help"}, "bad_args"),
                ("apps.default", {"type": "x; rm", "id": "firefox_firefox.desktop"}, "bad_args"),
                ("apps.permission", {"app": "evil", "table": "devices", "id": "camera", "allow": True}, "not_found"),
                ("apps.permission", {"app": "snap.firefox", "table": "devices", "id": "location", "allow": True},
                 "bad_args"),
                ("windows.close", {"id": 99}, "not_found"),
                ("color.set", {"device": "/evil", "enabled": True}, "not_found")):
            answer = await b.req(act, **args)
            assert answer["ok"] is False and answer["code"] == code, (act, answer)
        assert not [argv for argv in desk.ran if "SetPermission" in argv]
    within(desk, body)


def test_wayland_without_the_extension_says_when_it_comes(desk):
    desk.has_extension = False

    async def body(world, b):
        answer = await b.req("clip.get")
        assert answer["code"] == "not_supported" and "next log-out at mercy" in answer["msg"]
        assert (await b.ask("sub", topic="windows", args={}))["ok"]
        assert (await b.kind("ev"))["data"] == {"rows": [], "reason": "This comes after the next log-out at mercy."}
    within(desk, body)


def test_a_shared_pc_never_forwards_its_notifications(tmp_path, monkeypatch):
    desk = Desk(tmp_path, shared=True, pc="girni", session="x11")
    install(monkeypatch, desk)

    async def body(world, b):
        answer = await b.req("notify.forward", on=True)
        assert answer["code"] in ("refused", "not_supported")
        assert not world.app.prefs.get("notify.forward")
    within(desk, body, pc="girni", shared=True)


def test_the_notification_monitor_runs_only_while_it_is_wanted(desk):
    wanted = []

    async def body(world, b):
        world.root.answers["read"] = lambda message: {"wanted": list(wanted)}
        world.root.answers["forward"] = lambda message: None
        running = lambda: [argv for argv in desk.started if "monitor" in argv]      # noqa: E731
        await asyncio.sleep(0.2)
        assert not running()                                        # nothing wants them
        await b.req("notify.forward", on=True)
        await eventually(running)
        watcher = __import__("vpc.agent.desktop.notify", fromlist=["x"])._watchers[world.app]
        await eventually(lambda: watcher.proc is not None)
        forwards = lambda: [(c["app"], c["title"], c["chat"]) for c in world.root.of("forward")]        # noqa: E731
        await eventually(lambda: len(forwards()) == 2)              # the copy of GNOME's own shell is left out
        assert forwards() == [("a8app", "a8 title", True), ("org.gnome.Calculator", "a8 gtk title", True)]
        await b.req("notify.forward", on=False)
        await eventually(lambda: watcher.proc is None)
        desk.started.clear()
        world.root.calls.clear()
        wanted.append("forward")                                    # a phone wants them
        await eventually(lambda: world.later(31) or running())      # it asks vpc-root every 30 s
        await eventually(lambda: len(forwards()) == 2)
        assert [chat for _, _, chat in forwards()] == [False, False]        # to the phones, not into the chat
        wanted.clear()
        await eventually(lambda: world.later(31) or watcher.proc is None)
    within(desk, body)


@pytest.mark.parametrize("app,table,entry,allow,written", [
    ("snap.firefox", "location", "location", False, ["NONE", "194250126525"]),
    ("snap.firefox", "location", "location", True, ["EXACT", "194250126525"]),
    ("org.gnome.Calculator.desktop", "gnome", "shortcuts-inhibitor", True, ["GRANTED"]),
    ("org.gnome.Calculator", "background", "background", False, ["no"]),
    ("org.gnome.Calculator", "screenshot", "screenshot", True, ["yes"])])
def test_each_table_of_the_permission_store_gets_its_own_values(desk, app, table, entry, allow, written):
    store_table = {"gnome": "gnome", "location": "location"}.get(table, table)

    async def body(world, b):
        answer = await b.req("apps.permission", app=app, table=table, id=entry, allow=allow)
        assert answer["ok"], answer
        assert desk.store[(store_table, entry)][app] == written
    within(desk, body)


def test_the_permissions_of_an_app_and_of_a_snap_are_read(desk):
    async def body(world, b):
        plain = (await b.req("apps.permissions", id="org.gnome.Calculator.desktop"))["data"]
        assert [(p["id"], p["allow"]) for p in plain["portal"]] == [
            ("background", True), ("screenshot", False), ("shortcuts-inhibitor", False)] and plain["snap"] == []
        snap = (await b.req("apps.permissions", id="firefox_firefox.desktop"))["data"]
        assert [(p["app"], p["id"], p["allow"]) for p in snap["portal"]] == [
            ("snap.firefox", "background", False), ("snap.firefox", "camera", True), ("snap.firefox", "location", True)]
        assert snap["snap"] == [{"snap": "firefox", "plug": "camera", "connected": True},
                                {"snap": "firefox", "plug": "removable-media", "connected": False}]
    within(desk, body)
