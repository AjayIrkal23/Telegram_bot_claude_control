"""Which microphone and speaker a talk uses and what it does to their volume (contracts 14.6), against a stand-in of the
sound server: the one of this PC is never asked."""
import asyncio
import types

import pulsectl
import pytest
from test_dev_sound import NONE, Server, device, port

from vpc.agent.context import VpcError
from vpc.agent.devices import sound, talk

NS = types.SimpleNamespace
UNPLUGGED = port("jack", "Jack", pulsectl.PulsePortAvailableEnum.no)


class Room(Server):
    """A PC with a USB speakerphone (card 7) beside the sound card of its board (card 51)."""

    def __init__(self):
        super().__init__()
        self.sinks = [device("out_analog", 63, [0.6, 0.6], 51, description="Board Speaker"),
                      device("jabra_out", 70, [0.5, 0.5], 7, description="Jabra Speaker")]
        self.sources = [device("mic", 64, [0.35], 51, description="Board Mic"),
                        device("jabra_in", 71, [0.8], 7, description="Jabra Mic"),
                        device("out_analog.monitor", 62, [1, 1], 51)]
        self.cards = [NS(index=51, proplist={"device.bus": "pci"}), NS(index=7, proplist={"device.bus": "usb"})]

    def mute(self, obj, on):
        obj.mute = int(on)
        super().mute(obj, on)

    def speaker(self, name="jabra_out"):
        return next(one for one in self.sinks if one.name == name)

    def loud(self, name="jabra_out"):
        return [round(one, 3) for one in self.speaker(name).volume.values], bool(self.speaker(name).mute)

    def turn(self, *volumes, name="jabra_out"):
        self.speaker(name).volume = pulsectl.PulseVolumeInfo(list(volumes))


class App:
    def __init__(self):
        self.state = {}


class Ctx:
    def __init__(self, app=None, **env):
        self.app, self._env = app or App(), {"DISPLAY": ":99"} | env

    async def env(self):
        return self._env


@pytest.fixture
def room(monkeypatch):
    one = Room()
    monkeypatch.setattr(sound, "OPEN", lambda: one)
    return one


def data(ctx=None):
    return asyncio.run(talk.read(ctx or Ctx(), {}))


def pair(found):
    return tuple(found[kind] and found[kind]["ref"] for kind in ("mic", "speaker"))


# ---- which devices

@pytest.mark.parametrize("one", [device("auto_null", 0, [1], NONE), device("x.monitor", 1, [1], 51),
                                 device("virtual", 2, [1], NONE), device("empty", 3, [1], 51, ports=[UNPLUGGED])])
def test_what_is_not_a_device_for_talking(one):
    assert not talk.real(one)


def test_a_socket_that_cannot_tell_counts_as_plugged_in():
    unknown = port("jack", "Jack", pulsectl.PulsePortAvailableEnum.unknown)
    assert talk.real(device("out", 1, [1], 51, ports=[unknown]))


@pytest.mark.parametrize("sinks,sources,why", [
    ([device("auto_null", 0, [1], NONE)], [device("auto_null.monitor", 1, [1], NONE)], "none"),
    ([device("auto_null", 0, [1], NONE)], [device("mic", 1, [1], 51)], "no_speaker"),
    ([device("out", 0, [1], 51)], [device("out.monitor", 1, [1], 51)], "no_mic"),
    ([device("out", 0, [1], 51)], [device("virtual", 1, [1], NONE)], "no_mic"),
    ([device("out", 0, [1], 51, ports=[UNPLUGGED])], [device("mic", 1, [1], 51)], "no_speaker"),
])
def test_why_a_pc_cannot_talk(room, sinks, sources, why):
    room.sinks, room.sources = sinks, sources
    found = data()
    assert (found["ready"], found["why"]) == (False, why)


def test_without_a_desktop_nobody_is_there(room):
    found = data(Ctx(DISPLAY=""))
    assert (found["ready"], found["why"]) == (False, "nobody")
    assert data(Ctx(DISPLAY="", WAYLAND_DISPLAY="wayland-0"))["ready"]


def test_a_sound_server_that_does_not_answer_is_the_same_as_no_device(monkeypatch):
    def gone():
        raise pulsectl.PulseError("no server")
    monkeypatch.setattr(sound, "OPEN", gone)
    found = data()
    assert (found["ready"], found["why"], found["mics"], found["speakers"]) == (False, "none", [], [])


def test_the_usb_card_with_both_goes_before_the_default(room):
    found = data()
    assert pair(found) == ("jabra_in", "jabra_out") and found["ready"] and found["why"] is None
    assert found["mic"] == {"ref": "jabra_in", "name": "Jabra Mic"}
    assert found["auto"] == {"mic": "Jabra Mic", "speaker": "Jabra Speaker"}
    assert [one["ref"] for one in found["mics"]] == ["mic", "jabra_in"]       # no monitor
    assert found["chosen"] == {"mic": None, "speaker": None}
    assert not [done for done in room.done if done[0] == "default"]


def test_then_a_card_with_both_then_the_default_and_a_screen_last(room):
    room.cards[1].proplist["device.bus"] = "pci"
    assert pair(data()) == ("mic", "out_analog")        # two cards with both: the default of the two
    room.sources = [device("lone", 1, [1], 9), device("mic", 2, [1], 8)]
    hdmi = device("hdmi_out", 3, [1], 48, description="HDMI / DisplayPort")
    room.sinks = [hdmi, device("line", 4, [1], 47)]
    room.default_sink, room.default_source = "nothing", "mic"
    assert pair(data()) == ("mic", "line")
    room.default_sink = "hdmi_out"                      # the default counts even when it is a screen
    assert pair(data()) == ("mic", "hdmi_out")


def test_his_choice_is_used_and_comes_back_with_its_device(room):
    ctx = Ctx()
    asyncio.run(talk.pick(ctx, {"mic": "mic", "speaker": "out_analog"}))
    assert ctx.app.state["talk"] == {"mic": "mic", "speaker": "out_analog"}
    found = data(ctx)
    assert pair(found) == ("mic", "out_analog") and found["auto"]["speaker"] == "Jabra Speaker"
    gone = room.sinks.pop(0)                            # unplugged for the moment
    assert pair(data(ctx)) == ("mic", "jabra_out") and data(ctx)["chosen"]["speaker"] == "out_analog"
    asyncio.run(talk.pick(ctx, {"speaker": "out_analog"}))        # may be sent again
    assert ctx.app.state["talk"] == {"mic": None, "speaker": "out_analog"}
    room.sinks.insert(0, gone)
    assert pair(data(ctx)) == ("jabra_in", "out_analog")
    assert not [done for done in room.done if done[0] == "default"]


@pytest.mark.parametrize("args", [{"mic": "out_analog.monitor"}, {"speaker": "nothing"}, {"mic": "jabra_out"}])
def test_a_device_that_is_not_there_or_not_real_cannot_be_chosen(room, args):
    ctx = Ctx()
    with pytest.raises(VpcError) as refused:
        asyncio.run(talk.pick(ctx, args))
    assert refused.value.code == "not_found" and "talk" not in ctx.app.state


# ---- the volume

def steps(*calls):
    """One app, one call after the other: ("louder",), ("volume", 0.9), ("put_back",), or a function of the room."""
    app = App()

    async def run():
        for name, *rest in calls:
            if callable(name):
                name()
            else:
                await getattr(talk, name)(app, *rest)
    asyncio.run(run())
    return app.state


def test_before_a_tone_the_speaker_is_on_and_loud_enough_and_goes_back(room):
    room.turn(0.05, 0.1)
    room.speaker().mute = 1
    steps(("louder", "jabra_out"))
    assert room.loud() == ([0.2, 0.4], False)           # the balance stays
    state = steps(("louder", "jabra_out"), ("put_back",))
    assert "talk_before" not in state and room.loud() == ([0.2, 0.4], False)    # nothing was changed this time
    room.turn(0.1, 0.1)
    room.speaker().mute = 1
    state = steps(("louder", "jabra_out"), ("louder", "jabra_out"), ("put_back",))
    assert room.loud() == ([0.1, 0.1], True) and "talk_before" not in state


def test_the_old_values_are_noted_before_anything_is_changed(room):
    room.turn(0.1, 0.1)
    app = App()

    def refuses(obj, volume):
        assert app.state["talk_before"]["volumes"] == pytest.approx([0.1, 0.1])
        raise pulsectl.PulseError("gone")
    room.volume_set = refuses
    with pytest.raises(VpcError):
        asyncio.run(talk.louder(app, "jabra_out"))
    assert app.state["talk_before"]["set"]["volumes"] == pytest.approx([0.4, 0.4])


def test_the_slider_never_goes_below_40_and_leaves_a_mute(room):
    room.turn(0.6, 0.6)
    steps(("louder", "jabra_out"), ("volume", 0.1))
    assert room.loud() == ([0.4, 0.4], False)
    steps(("louder", "jabra_out"), (lambda: setattr(room.speaker(), "mute", 1),), ("volume", 0.9))
    assert room.loud() == ([0.9, 0.9], True)
    steps(("volume", 0.9))                               # no line, no tone: nothing is noted, nothing moves
    assert room.loud() == ([0.9, 0.9], True)


def test_what_somebody_else_changed_meanwhile_stays(room):
    room.turn(0.1, 0.1)
    room.speaker().mute = 1
    steps(("louder", "jabra_out"), (lambda: room.turn(0.7, 0.7),), ("put_back",))
    assert room.loud() == ([0.7, 0.7], True)            # his volume stays; the mute was still ours


def test_what_a_later_tone_has_to_change_again_is_the_new_old_value(room):
    room.turn(0.6, 0.6)
    steps(("louder", "jabra_out"), (lambda: room.turn(0.2, 0.2),), ("louder", "jabra_out"), ("put_back",))
    assert room.loud() == ([0.2, 0.2], False)
    room.turn(0.6, 0.6)
    steps(("louder", "jabra_out"), (lambda: room.turn(0.8, 0.8),), ("volume", 0.5), ("put_back",))
    assert room.loud() == ([0.8, 0.8], False)
    room.turn(0.6, 0.6)                                 # the same for a mute made at the PC between two tones
    steps(("louder", "jabra_out"), (lambda: setattr(room.speaker(), "mute", 1),), ("louder", "jabra_out"),
          ("put_back",))
    assert room.loud() == ([0.6, 0.6], True)


def test_a_speaker_that_is_unplugged_gets_its_volume_back_later(room):
    room.turn(0.1, 0.1)
    app, gone = App(), []

    async def run():
        await talk.louder(app, "jabra_out")
        gone.append(room.sinks.pop(1))
        await talk.put_back(app)
        assert "talk_before" in app.state
        room.sinks.append(gone.pop())
        await talk.put_back(app)
    asyncio.run(run())
    assert room.loud() == ([0.1, 0.1], False) and "talk_before" not in app.state


def test_what_a_look_tells(room):
    room.turn(1.4, 1.4)
    assert asyncio.run(talk.look("jabra_in", "jabra_out")) == {"value": 1.0, "muted": False, "mic_muted": False,
                                                              "sockets": ("line", "line"), "fixed": ()}
    room.turn(0, 0)
    room.sources[0].mute, room.speaker().port_active = 1, UNPLUGGED
    assert asyncio.run(talk.look("mic", "jabra_out")) == {"value": 0, "muted": True, "mic_muted": True,
                                                          "sockets": None, "fixed": ("mic",)}      # the board's one
