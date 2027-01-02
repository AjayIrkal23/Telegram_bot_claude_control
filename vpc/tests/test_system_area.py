"""The area as the app meets it: the real agent, a fake vpc-root and a browser. Every action and every topic of the
package is called once and answers in the shape of contracts 10. No program of this PC runs except `sleep` of the test's
own: `env.run` only answers."""
import asyncio
import os
import subprocess
from types import SimpleNamespace

import pytest
from test_agent_core_world import World
from test_system_containers import LOG, WEB, Docker

from vpc.agent import env
from vpc.agent.areas import system
from vpc.agent.system import containers, course, impact, pm2, updates

DISPLAY = ("loginctl", "show-user")
ANSWERS = {
    DISPLAY: "2\n",
    ("loginctl", "list-sessions"): "      2 1000 mercy seat0 3770 user tty2 no -\n",
    ("loginctl", "show-session"): "Id=2\nName=mercy\nType=wayland\nState=active\nClass=user\n"
                                  "Remote=no\nLockedHint=yes\n",
    ("loginctl",): "",
    ("busctl", "--user", "--json=short", "call"): '{"type":"t","data":[5000]}',
    ("busctl",): "",
    ("tmux",): "rc-a 0\nrc-b 0\n",
    ("systemctl", "list-units"): "[]",
    ("systemctl", "--user", "show"): "Id=a.service\nNames=a.service\nLoadState=loaded\n",
    ("systemctl", "--user"): "",
    ("systemctl", "list-unit-files"): "[]",
    ("systemctl", "list-timers"): "[]",
    ("systemctl", "show"): "Id=a.service\nRestart=no\nNames=a.service\nLoadState=loaded\n",
    ("systemctl", "is-active"): "inactive\n" * 20,
    ("systemctl",): "",
    ("journalctl",): '{"__CURSOR":"s=1","__REALTIME_TIMESTAMP":"1000000","MESSAGE":"hi","PRIORITY":"4"}\n',
    ("pm2", "jlist"): '[{"pm_id":0,"name":"x","monit":{"cpu":0,"memory":1},"pm2_env":{"status":"online"}}]',
    ("pm2",): "",
    ("apt-cache",): "htop\n",
    ("apt-get",): "0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.\n",
    ("apt-config",): 'APT::Periodic::Unattended-Upgrade "1";\n',
    ("fwupdmgr",): "{}",
    ("getent", "passwd"): "mercy:x:1000:1000:A:/home/mercy:/bin/bash\n",
    ("getent", "group"): "sudo:x:27:mercy\n",
    ("ionice",): "",
    ("ip",): '[{"ifname":"lo","addr_info":[]}]',
}
ran: list = []


@pytest.fixture(autouse=True)
def only_answers(tmp_path, monkeypatch):
    async def run(argv, stdin=None, timeout=20, env=None):
        ran.append(list(argv))
        for length in range(len(argv), 0, -1):
            if tuple(argv[:length]) in ANSWERS:
                return 0, ANSWERS[tuple(argv[:length])], ""
        raise AssertionError(f"this command was not expected: {argv}")

    async def yes():
        return True

    async def session_env(extra=None):
        return {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/x", "PATH": "/usr/bin"}
    ran.clear()
    monkeypatch.setattr(env, "run", run)
    monkeypatch.setattr(env, "desktop", yes)
    monkeypatch.setattr(env, "desktop_env", session_env)
    monkeypatch.setattr(pm2, "daemon_env", lambda: {"PATH": "/usr/bin"})
    monkeypatch.setattr(impact, "send", lambda packet, address: None)
    monkeypatch.setattr(containers, "DOCKER_PID", str(tmp_path))                 # it runs
    monkeypatch.setattr(updates, "SNAPD", str(tmp_path / "no-snapd"))
    monkeypatch.setattr(containers, "SOCKET", str(tmp_path / "d.sock"))
    updates.forget()


def within(body, **config):
    """Runs body(world, browser) with the fake vpc-root, unlocked."""
    async def run():
        async with World(areas={"system": system}, wake={"girni": "04:42:1a:1b:a6:0c"}, **config) as world:
            world.root.answers["read"] = lambda message: []
            browser = await world.browser(unlocked=True)
            await body(world, browser)
    asyncio.run(run())


async def topic(browser, name, **args):
    """The first answer of a topic."""
    browser.number += 1
    number = browser.number
    await browser.send(t="sub", id=number, topic=name, args=args)
    first = await browser.until(lambda m: m.get("id") == number and m["t"] in ("ev", "res"))
    if first["t"] == "res":
        assert first["ok"], first
        first = await browser.until(lambda m: m.get("id") == number and m["t"] in ("ev", "res"), 15)
    assert first["t"] == "ev", first
    await browser.send(t="unsub", id=number)
    return first["data"]


def test_every_topic_answers_in_its_shape(tmp_path):
    async def body(world, browser):
        live = await topic(browser, "live")
        assert set(live) == {"cpu", "mem", "gpu", "disk", "net", "uptime_s"}
        assert set(live["cpu"]) == {"pct", "cores", "mhz", "load", "temp_c"}
        assert set(live["mem"]) == {"total", "used", "swap_total", "swap_used", "pressure"}
        slow = await topic(browser, "slow")
        assert {"disks", "temps", "fans", "smart", "claude_sessions"} <= set(slow) and slow["claude_sessions"] == 2
        identity = await topic(browser, "identity")
        assert set(identity) == {"os", "kernel", "cpu", "threads", "ram_total", "gpus", "boot_at", "reboot_required"}
        procs = await topic(browser, "procs", sort="cpu", q="", tree=False)
        assert procs["total"] > 0 and {"pid", "ppid", "start", "name", "user", "cpu", "rss", "nice", "unit",
                                       "own"} <= set(procs["rows"][0])
        assert await topic(browser, "services", scope="system") == {"rows": [], "failed": 0}
        assert await topic(browser, "timers") == {"rows": []}
        journal = await topic(browser, "journal", follow=False)
        assert journal["rows"][0] == {"t": 1.0, "prio": 4, "unit": "", "msg": "hi"} and journal["cursor"] == "s=1"
        updates_ = await topic(browser, "updates")
        assert set(updates_) == {"apt", "snap", "firmware", "reboot_required", "auto", "listed_at"}
        sessions = await topic(browser, "sessions")
        assert sessions["rows"][0]["idle_s"] == 5 and sessions["rows"][0]["locked"] is True
        assert (await topic(browser, "users"))["rows"][0]["admin"] is True
        assert (await topic(browser, "pm2"))["rows"][0]["name"] == "x"
        async with Docker(containers.SOCKET, LOG[:1]):
            boxes = await topic(browser, "containers")
            assert boxes["rows"][0]["id"] == WEB
            lines = await topic(browser, "container_logs", id=WEB, follow=False)
            assert [row["line"] for row in lines["rows"]] == ["hello", "red"]
    within(body)


def test_a_locked_pc_shows_no_command_line_and_keeps_the_closed_topics_shut():
    async def body(world, browser):
        world.root.unlocked.clear()
        world.root.event("locked", sid=browser.ready["sid"], reason="expired")
        await browser.kind("locked")
        for name in ("services", "journal", "containers", "container_logs", "pm2", "timers", "users"):
            answer = await browser.ask("sub", topic=name, args={})
            assert answer["ok"] is False and answer["code"] == "locked", name
        rows = (await topic(browser, "procs"))["rows"]
        assert rows and all("cmd" not in row for row in rows)
    within(body)


def test_every_action_of_the_area_answers(monkeypatch):
    child = subprocess.Popen(["/usr/bin/sleep", "60"])
    with open(f"/proc/{child.pid}/stat", "rb") as file:
        start = int(file.read().rsplit(b")", 1)[1].split()[19])
    who = {"pid": child.pid, "start": start}

    async def body(world, browser):
        async def ok(act, **args):
            answer = await browser.req(act, **args)
            assert answer["ok"], (act, answer)
            return answer.get("data")

        async def signed(act):
            world.root.acts[act] = {"allow": {"act": act, "args": {}}}
            answer = await browser.signed(act)
            assert answer["ok"], (act, answer)
            return answer.get("data")
        await ok("proc.nice", nice=5, **who)
        await ok("proc.ionice", **who, **{"class": "idle"})
        await ok("proc.signal", sig="term", **who)
        assert child.wait(5) == -15
        await ok("svc.user", unit="a.service", op="start")
        await ok("pm2.op", id=0, name="x", op="restart")
        assert await ok("pkg.simulate", op="upgrade") == {"install": [], "remove": [], "upgrade": []}
        await ok("power.lock")
        assert await signed("power.unlock") == {"changed": True}
        await ok("power.screen_off")
        await ok("power.screen_on")
        await ok("power.profile", name="balanced")
        assert await ok("power.impact") == {"running": [], "users": [{"user": "mercy", "idle_s": 5}]}
        await signed("power.logout")
        monkeypatch.setattr(impact.sysfs, "listing", lambda path: ["x"])
        assert (await browser.req("power.wake", name="girni"))["code"] == "failed"      # no port with a broadcast
        assert (await browser.req("power.wake", name="other"))["code"] == "not_found"
        assert ["loginctl", "lock-session", "2"] in ran and ["loginctl", "terminate-session", "2"] in ran
    try:
        within(body)
    finally:
        child.kill()
        child.wait()


def test_the_area_says_what_this_pc_can_do():
    async def body(world, browser):
        caps = browser.ready["caps"]
        assert caps["wake"] == ["girni"] and caps["pm2"] is True and "docker" in caps
    within(body)


def test_another_pc_without_wake_and_pm2(monkeypatch):
    monkeypatch.setattr(pm2, "daemon_env", lambda: None)

    async def body(world, browser):
        assert browser.ready["caps"]["pm2"] is False
        assert (await browser.req("pm2.op", id=0, name="x", op="stop"))["code"] == "not_supported"
    within(body)


def test_the_agent_keeps_the_course_of_the_processor_from_its_start_on():
    started = []
    app = SimpleNamespace(clock=SimpleNamespace(sleep=asyncio.sleep), spawn=started.append)
    asyncio.run(system.setup(app))
    [work] = started
    assert work.cr_code is course.keep.__code__
    work.close()


def test_the_uid_of_the_test_is_an_ordinary_one():
    assert os.getuid() != 0
