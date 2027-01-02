"""Notifications over a bus of their own, with the real `notify-send` and `busctl monitor`: what he types arrives as he
typed it, and what a program shows is forwarded in plain words. Nothing reaches the real desktop."""
import asyncio
import html
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from data.desktop.bus import Bus
from data.desktop.desktop import Desk, install
from test_agent_core_world import World, eventually

from vpc.agent.areas import desktop
from vpc.agent.desktop import notify

NOTICES = ["/usr/bin/python3", "-I", "-B", str(Path(__file__).parent / "data" / "desktop" / "notices.py")]


@pytest.fixture
def desk(tmp_path, monkeypatch):
    with Bus(tmp_path) as bus:
        made = Desk(tmp_path)
        made.env |= bus.env
        assert "/tmp/" in made.env["DBUS_SESSION_BUS_ADDRESS"], "this could reach the real desktop"
        install(monkeypatch, made)
        server = subprocess.Popen([*NOTICES, "serve"], env=made.env, stdout=subprocess.PIPE, text=True)
        assert server.stdout.readline().strip() == "owned"
        made.server = server
        yield made
        server.kill()
        server.wait()


@pytest.mark.skipif(not shutil.which("notify-send"), reason="not here: notify-send")
@pytest.mark.parametrize("title,text", [
    ("Path", r"C:\temp\new\101 and \\server"), ("Sign", "a < b & c > d &amp; <b>not bold</b>"), ("-a", "--help"),
    (r"ti\ntle & <i>", "50% %s"), ("ಕನ್ನಡ 😀", "two\nlines\tand a tab"), ("No text", "")])
def test_what_he_types_arrives_as_he_typed_it(desk, monkeypatch, title, text):
    real = desk.answer

    def answer(argv):
        if argv[0] != "notify-send":
            return real(argv)
        done = subprocess.run(argv, env=desk.env, capture_output=True, text=True, timeout=10)
        return done.returncode, done.stdout, done.stderr
    monkeypatch.setattr(desk, "answer", answer)
    asyncio.run(notify.send(desk.ctx, {"title": title, "text": text}))
    app, shown_title, body = json.loads(desk.server.stdout.readline())
    assert (app, shown_title) == ("Docketrun Assist", title)
    assert re.search(r"<(?!/?[biu]>)|&(?!amp;|quot;|apos;|lt;|gt;)", body) is None       # else GNOME shows it raw
    assert "<" not in body and html.unescape(body) == text


@pytest.mark.parametrize("body,plain", [
    ("Tom &amp; Jerry", "Tom & Jerry"), ("<b>Asha</b>: x &lt; y", "Asha: x < y"), ("a < b & c", "a < b & c"),
    ("https://a.example/?a=1&copy=2", "https://a.example/?a=1&copy=2"), ("&amp;lt;", "&lt;"), ("<br>", "<br>")])
def test_the_markup_of_a_notification_is_not_forwarded(body, plain):
    line = {"member": "Notify", "payload": {"data": ["Chat", 0, "", "T &amp; T", body, [], {}, -1]}}
    assert notify.read_line(json.dumps(line).encode()) == ("Chat", "T &amp; T", plain)      # a title has no markup


@pytest.mark.parametrize("side", [64, 300])
def test_a_notification_with_a_picture_in_it_is_forwarded(desk, side):
    """`busctl` writes the picture out as numbers: one of 256 x 256, a usual icon, makes a line of more than 1 MB."""
    async def body(world, b):
        world.root.answers["forward"] = lambda message: None
        assert (await b.req("notify.forward", on=True))["ok"]
        await eventually(lambda: notify._watchers[world.app].proc is not None)

        found = []
        for _ in range(20):                                 # until the monitor listens
            sender = await asyncio.create_subprocess_exec(*NOTICES, "picture", str(side), env=desk.env)
            assert await sender.wait() == 0
            await asyncio.sleep(0.3)
            found = [(c["app"], c["title"], c["body"]) for c in world.root.of("forward")]
            if found:
                break
        assert set(found) == {("Chat", "Asha", "with a picture")}

    async def run():
        async with World(areas={"desktop": desktop}) as world:
            world.root.answers["read"] = lambda message: {"wanted": []}
            await body(world, await world.browser(unlocked=True))
    asyncio.run(run())
