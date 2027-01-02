"""Sound against a stand-in of the server, shaped like what pulsectl gave on mercy (two outputs, one input, a monitor
of an output, one program) and on girni (only a dummy output)."""
import asyncio
import types

import pulsectl
import pytest
from vpc.agent.context import VpcError
from vpc.agent.devices import sound
from vpc.tests.data.net_dev.fakes import FakeCtx

NS = types.SimpleNamespace
NONE = 0xFFFFFFFF


def port(name, text, available=pulsectl.PulsePortAvailableEnum.yes):
    return NS(name=name, description=text, available=available)


def device(name, index, volumes, card=1, mute=0, ports=(), active=0, description=""):
    ports = list(ports) or [port("line", "Line Out")]
    return NS(name=name, index=index, volume=NS(values=list(volumes)), card=card, mute=mute, port_list=ports,
              port_active=ports[active], description=description or name)


class Server:
    def __init__(self, dummy=False):
        card = NONE if dummy else 51
        self.sinks = [device("out_analog", 63, [1.0, 1.0], card, description="Ryzen Analog Stereo",
                             ports=[port("line", "Line Out"),
                                    port("phones", "Headphones", pulsectl.PulsePortAvailableEnum.no)])]
        self.sources = [device("mic", 64, [0.35, 0.35], card), device("out_analog.monitor", 62, [1, 1], card)]
        if not dummy:
            self.sinks.append(device("out_hdmi", 58, [0.4, 0.4], 48))
        else:
            self.sinks = [device("auto_null", 0, [0.82, 0.82], NONE, description="Dummy Output")]
            self.sources = []
        self.inputs = [NS(index=7, name="playback", sink=63, mute=0, volume=NS(values=[0.5, 0.5]),
                          proplist={"application.name": "<script>"})]
        self.cards = [NS(name="card0", proplist={"device.description": "Ryzen HD"}, profile_active=NS(name="stereo"),
                         profile_list=[NS(name="stereo", description="Stereo", available=1),
                                       NS(name="off", description="Off", available=1)])]
        self.done, self.default_sink, self.default_source = [], "out_analog", "mic"

    def __enter__(self):
        return self

    def __exit__(self, *error):
        pass

    def connect(self, timeout=None):
        pass

    def server_info(self):
        return NS(server_name="PulseAudio (on PipeWire 1.6.2)", default_sink_name=self.default_sink,
                  default_source_name=self.default_source)

    def sink_list(self):
        return self.sinks

    def source_list(self):
        return self.sources

    def sink_input_list(self):
        return self.inputs

    def card_list(self):
        return self.cards

    def volume_set(self, obj, volume):
        obj.volume = volume
        self.done.append(("volume", obj.name, [round(v, 3) for v in volume.values]))

    def mute(self, obj, on):
        self.done.append(("mute", obj.name, on))

    def default_set(self, obj):
        self.done.append(("default", obj.name))

    def port_set(self, obj, name):
        self.done.append(("port", obj.name, name))

    def card_profile_set(self, card, name):
        self.done.append(("profile", card.name, name))

    def sink_input_move(self, stream, sink):
        self.done.append(("move", stream, sink))


@pytest.fixture
def server(monkeypatch):
    one = Server()
    monkeypatch.setattr(sound, "OPEN", lambda: one)
    return one


def ctx(overamp="false", stores=True, **more):
    """gsettings as it is: what was set is what is read. stores=False: on a full disk it ends well and keeps the old."""
    made = FakeCtx(runs=[(["gsettings", "get"], f"{overamp}\n"), (["gsettings", "set"], ""), (["gst-launch-1.0"], "")],
                   **more)
    real = made.run

    async def run(argv, *args, **options):
        if stores and argv[:2] == ["gsettings", "set"]:
            made.runs[0] = (["gsettings", "get"], f"{argv[-1]}\n")
        return await real(argv, *args, **options)
    made.run = run
    return made


def run(handler, context=None, **args):
    return asyncio.run(handler(context or ctx(), args))


def test_the_topic_shows_outputs_inputs_programs_and_cards_but_no_monitor(server):
    data = run(sound.read)
    assert [s["ref"] for s in data["sinks"]] == ["out_analog", "out_hdmi"]
    analog = data["sinks"][0]
    assert analog["volume"] == 1.0 and analog["default"] and analog["balance"] == 0.0 and analog["port"] == "line"
    assert [p["available"] for p in analog["ports"]] == [True, False]
    assert [s["ref"] for s in data["sources"]] == ["mic"]           # what an output plays is no microphone
    assert data["streams"] == [{"index": 7, "app": "<script>", "sink": "out_analog", "volume": 0.5, "mute": False}]
    assert data["cards"][0]["profile"] == "stereo" and data["overamp"] is False


def test_balance_is_reckoned_as_the_desktop_does():
    assert sound.balance([0.5, 1.0]) == 0.5 and sound.balance([1.0, 0.25]) == -0.75
    assert sound.balance([0.7, 0.7]) == 0 and sound.balance([0.5]) is None


def test_a_volume_keeps_the_balance(server):
    server.sinks[1].volume.values = [0.2, 0.4]
    run(sound.volume, kind="sink", ref="out_hdmi", value=0.8)
    assert server.done == [("volume", "out_hdmi", [0.4, 0.8])]


def test_over_100_only_with_louder_switched_on(server):
    with pytest.raises(VpcError) as refused:
        run(sound.volume, kind="sink", ref="out_analog", value=1.2)
    assert refused.value.code == "refused" and server.done == []
    run(sound.volume, ctx("true"), kind="sink", ref="out_analog", value=1.2)
    assert server.done[0][2] == [1.2, 1.2]


def test_balance_of_a_device_with_two_sides(server):
    run(sound.set_balance, kind="sink", ref="out_analog", value=-0.25)
    assert server.done == [("volume", "out_analog", [1.0, 0.75])]


def test_mute_port_profile_and_move(server):
    run(sound.mute, kind="stream", ref="7", on=True)
    run(sound.port, kind="sink", ref="out_analog", port="phones")
    run(sound.profile, card="card0", profile="off")
    run(sound.move, stream=7, sink="out_hdmi")
    assert server.done == [("mute", "playback", True), ("port", "out_analog", "phones"), ("profile", "card0", "off"),
                           ("move", 7, 58)]


@pytest.mark.parametrize("handler, args", [
    (sound.mute, {"kind": "sink", "ref": "nope", "on": True}),
    (sound.port, {"kind": "sink", "ref": "out_analog", "port": "x"}),
    (sound.profile, {"card": "card0", "profile": "x"}), (sound.move, {"stream": 9, "sink": "out_hdmi"})])
def test_a_name_that_the_server_does_not_list_is_not_found(server, handler, args):
    with pytest.raises(VpcError) as unknown:
        run(handler, **args)
    assert unknown.value.code == "not_found" and server.done == []


def test_a_new_default_output_takes_what_plays_with_it(server):
    run(sound.default, kind="sink", ref="out_hdmi")
    assert server.done == [("default", "out_hdmi"), ("move", 7, 58)]
    server.done.clear()
    run(sound.default, kind="source", ref="mic")
    assert server.done == [("default", "mic")]


def test_the_test_tone_goes_to_one_side_of_a_listed_output(server):
    context = ctx()
    run(sound.test, context, ref="out_analog", side="left")
    argv = context.commands("gst-launch-1.0")[0]
    assert "device=out_analog" in argv and "panorama=-1" in argv and "num-buffers=50" in argv
    with pytest.raises(VpcError):                   # a name that is not there must never reach the pipeline
        run(sound.test, context, ref="no-such", side="left")
    assert len(context.commands("gst-launch-1.0")) == 1


def test_an_output_name_that_could_change_the_pipeline_gets_no_tone(server):
    server.sinks[0].name = "x ! filesink location=/tmp/a"
    context = ctx()
    with pytest.raises(VpcError) as refused:
        run(sound.test, context, ref="x ! filesink location=/tmp/a", side="left")
    assert refused.value.code == "not_supported" and context.commands("gst-launch-1.0") == []


def test_louder_off_turns_down_what_is_above_100(server):
    server.sinks[0].volume.values = [1.3, 1.3]
    context = ctx("true")
    run(sound.set_overamp, context, on=False)
    assert context.commands("gsettings", "set")[0][-1] == "false"
    assert server.done == [("volume", "out_analog", [1.0, 1.0])]


def test_louder_that_the_desktop_did_not_store_is_said(server):
    server.sinks[0].volume.values = [1.3, 1.3]
    with pytest.raises(VpcError, match="did not keep"):
        run(sound.set_overamp, ctx("true", stores=False), on=False)
    assert server.done == []                        # it is still allowed above 100: nothing is turned down


def test_a_dummy_output_is_no_sound_output(monkeypatch):
    monkeypatch.setattr(sound, "OPEN", lambda: Server(dummy=True))
    assert asyncio.run(sound.has_output()) is False


def test_a_server_that_does_not_answer_is_said_so(monkeypatch):
    def broken():
        raise pulsectl.PulseError("no")
    monkeypatch.setattr(sound, "OPEN", broken)
    with pytest.raises(VpcError, match="sound system"):
        run(sound.read)
