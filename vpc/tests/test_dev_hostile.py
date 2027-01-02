"""Sound, media and the bus when the other side hangs, is missing or sends nonsense. Stand-ins only."""
import asyncio
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from dbus_fast import Variant
from test_dev_sound import Server, ctx
from vpc.agent.areas import devices
from vpc.agent.context import VpcError
from vpc.agent.devices import bluetooth, bus, camera, media, sound
from vpc.tests.data.net_dev.dbusfake import Player, private_bus
from vpc.tests.data.net_dev.fakes import FakeCtx

ROOT = str(Path(__file__).parents[2])
NAME = "org.mpris.MediaPlayer2.test"


class Stuck(Server):
    """A sound server that takes the connection and then never answers."""

    def __init__(self, free: threading.Event, opened: list):
        super().__init__()
        self.free = free
        opened.append(1)

    def sink_list(self):
        self.free.wait()
        return self.sinks


@pytest.fixture
def stuck(monkeypatch):
    free, opened = threading.Event(), []
    monkeypatch.setattr(sound, "OPEN", lambda: Stuck(free, opened))
    monkeypatch.setattr(sound, "WAIT", 0.2, raising=False)
    release = threading.Timer(3, free.set)          # whatever happens, no thread stays for ever
    release.start()
    yield opened
    release.cancel()
    free.set()


def test_a_sound_server_that_hangs_is_given_up_and_holds_at_most_two_threads(stuck):
    async def go():
        for _ in range(4):
            with pytest.raises(VpcError) as late:
                await sound.read(ctx(), {})
            assert late.value.code == "timeout" and "sound system" in late.value.msg

    began = time.monotonic()
    asyncio.run(go())
    assert time.monotonic() - began < 6 and len(stuck) <= 2


def test_a_hung_sound_server_does_not_take_bluetooth_and_the_camera_with_it(monkeypatch, stuck):
    monkeypatch.setattr(sound, "WAIT", 10)          # caps has 3 s in all, whatever a reading may take
    monkeypatch.setattr(bluetooth, "present", lambda: True)
    monkeypatch.setattr(camera, "devices", lambda: [])
    took = []

    async def go():
        began = time.monotonic()
        found = await devices.caps(FakeCtx())
        took.append(time.monotonic() - began)
        return found
    assert asyncio.run(go()) == {"bluetooth": True, "sound_out": False, "camera": False}
    assert took[0] < 2.8


class Patient(Server):
    """pulsectl 24.12 with a `timeout` returns only when that time is over, connected or not."""

    def connect(self, timeout=None):
        time.sleep(timeout or 0)


def test_a_sound_server_that_answers_is_not_waited_for(monkeypatch):
    monkeypatch.setattr(sound, "OPEN", Patient)
    began = time.monotonic()
    assert asyncio.run(sound.has_output()) is True
    assert time.monotonic() - began < 1


def test_a_pc_without_the_sound_library_keeps_the_other_devices(tmp_path):
    (tmp_path / "pulsectl").mkdir()
    (tmp_path / "pulsectl" / "__init__.py").write_text("raise OSError('libpulse.so.0: cannot open')\n")
    code = ("import asyncio\nfrom vpc.agent.areas import devices\nfrom vpc.agent.devices import sound\n"
            "try:\n    asyncio.run(sound.has_output())\nexcept Exception as e:\n    print(e.code)\n")
    done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=30,
                          env=os.environ | {"PYTHONPATH": f"{tmp_path}{os.pathsep}{ROOT}"})
    assert done.stdout.strip() == "not_supported", done.stderr


def test_louder_off_also_turns_down_inputs_and_programs(monkeypatch):
    server = Server()
    server.sources[0].volume.values = [1.3, 1.3]
    server.inputs[0].volume.values = [1.4, 0.7]
    monkeypatch.setattr(sound, "OPEN", lambda: server)
    asyncio.run(sound.set_overamp(ctx("true"), {"on": False}))
    assert server.done == [("volume", "mic", [1.0, 1.0]), ("volume", "playback", [1.0, 0.5])]


def test_the_monitor_of_an_output_is_no_microphone_even_when_it_is_named(monkeypatch):
    server = Server()
    monkeypatch.setattr(sound, "OPEN", lambda: server)
    with pytest.raises(VpcError) as unknown:
        asyncio.run(sound.default(ctx(), {"kind": "source", "ref": "out_analog.monitor"}))
    assert unknown.value.code == "not_found" and server.done == []


def players(work, *stand_ins):
    with private_bus() as address:
        async def go():
            bus.SYSTEM = address
            running = []
            try:
                for make in stand_ins:
                    running.append(await make(address).__aenter__())
                fake = FakeCtx(env={"DBUS_SESSION_BUS_ADDRESS": address})
                return await asyncio.wait_for(work(running, fake), 8)
            finally:
                for one in running:
                    await one.__aexit__()
                bus.close()
        try:
            return asyncio.run(go())
        finally:
            bus.SYSTEM = None


class Silent(Player):
    def _handle(self, message):
        return True if message.member == "GetAll" else super()._handle(message)


def test_a_player_that_does_not_answer_holds_nobody_up(monkeypatch):
    monkeypatch.setattr(media, "ASK", 0.3, raising=False)

    async def work(running, fake):
        return await media.read(fake, {})
    rows = players(work, Player, lambda address: Silent(address, "org.mpris.MediaPlayer2.hung"))["players"]
    assert [p["player"] for p in rows] == [NAME]


def test_nonsense_from_a_player_does_not_break_the_page():
    async def work(running, fake):
        face = running[0].objects["/org/mpris/MediaPlayer2"]["org.mpris.MediaPlayer2.Player"]
        face["Metadata"] = Variant("a{sv}", {
            "xesam:title": Variant("s", "x" * 100_000), "xesam:artist": Variant("ax", [1, 2]),
            "mpris:length": Variant("s", "long"), "mpris:trackid": Variant("s", "spotify:track:1")})
        face["Position"] = Variant("s", "here")
        face["Volume"] = Variant("d", float("nan"))
        data = await media.read(fake, {})
        await media.do(fake, {"player": NAME, "op": "seek", "value": 3000})
        return data, [(c[1], tuple(c[2])) for c in running[0].calls if c[1] in ("Seek", "SetPosition")]
    data, moved = players(work, Player)
    one = data["players"][0]
    assert one["artist"] == "1, 2" and len(one["title"]) == 300
    assert (one["position_ms"], one["length_ms"], one["volume"]) == (0, 0, None)
    assert moved == [("Seek", (3_000_000,))]                # a track id that is no object path cannot be sent back


@pytest.mark.parametrize("ends", [EOFError(), None])
def test_a_bus_that_drops_in_the_middle_of_a_question_is_said_so(ends):
    class Dropped:
        async def call(self, message):
            if ends:
                raise ends
    with pytest.raises(VpcError, match="bus"):
        asyncio.run(bus.call(Dropped(), "org.x", "/", "org.x", "Y"))
