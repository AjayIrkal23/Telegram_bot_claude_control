"""The sound of a conversation at the PC (SPEC talk 5.6, 5.8) with the real GStreamer chain, each test in a sound server
of its own (`data/talk/room.py`, run by /usr/bin/python3). The sound server of the PC is never touched."""
import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

from vpc.talk.chain_ref import SINK_WAIT, Played, Stream

ROOM = Path(__file__).parent / "data" / "talk" / "room.py"
pytestmark = pytest.mark.skipif(not shutil.which("pulseaudio"), reason="the test room is a PulseAudio of its own")


def scene(name: str, **options) -> dict:
    done = subprocess.run(["/usr/bin/python3", "-I", "-B", str(ROOM), name, json.dumps(options)],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout.splitlines()[-1])


def db(sent: float, against: float) -> float:
    return 20 * math.log10(max(sent, 1e-3) / max(against, 1e-3))


def test_him_alone_then_both_then_the_room_alone_with_an_echo():
    found = scene("talk", gain=0.4, him=[[0, 14]], voice=[[8, 20]], seconds=20,
                  windows={"echo": [4, 8], "both": [8.3, 14], "alone": [14.3, 20]})
    echo_db = db(*found["echo"])                                    # sent against the raw microphone
    both_db, room_db = db(found["both"][0], found["alone"][1]), db(*found["alone"])
    print(f"echo {echo_db:.0f} dB, both {both_db:+.1f} dB, room alone {room_db:+.1f} dB")
    assert found["path"] and found["echo"][1] > 500, "the echo never reached the microphone"
    assert echo_db <= -25 and both_db >= -8 and room_db >= -3
    assert found["gone"] == [] and 950 <= found["packets"] <= 1060 and found["sizes"] == [60]


def test_both_from_the_first_second():
    found = scene("talk", gain=0.4, him=[[0, 20]], voice=[[0, 10]], seconds=20,
                  windows={"both": [1, 10], "echo": [11, 20]})
    both_db, echo_db = db(*found["both"]), db(*found["echo"])
    print(f"both {both_db:+.1f} dB, afterwards echo {echo_db:.0f} dB")
    assert found["echo"][1] > 500 and both_db >= -8 and echo_db <= -25


def test_a_headset_and_a_room_12_db_quieter_than_he_is():
    found = scene("talk", gain=0, him=[[0, 14]], voice=[[8, 20]], seconds=20, room_level=750,
                  windows={"him": [1, 8], "both": [8.3, 14], "alone": [14.3, 20]})
    both_db, room_db = db(found["both"][0], found["alone"][1]), db(*found["alone"])
    print(f"both {both_db:+.1f} dB, room alone {room_db:+.1f} dB")
    assert found["alone"][1] > 300 and both_db >= -8 and room_db >= -3
    assert found["him"][0] < 100


def test_his_voice_is_in_the_room_within_300_ms():
    found = scene("ear")
    print(f"app to ear {found['late'] * 1000:.0f} ms")
    assert found["late"] <= 0.3 and 970 <= found["hertz"] <= 1030


def test_the_room_is_in_the_packets_within_300_ms():
    found = scene("mouth")
    print(f"mouth to packet {found['late'] * 1000:.0f} ms")
    assert found["late"] <= 0.3 and 970 <= found["hertz"] <= 1030


def test_late_and_lost_packets_leave_no_long_gap():
    found = scene("jitter")
    print(f"longest gap {found['gap_ms']} ms, {found['lost']} packets lost")
    assert found["lost"] >= 8 and found["heard_s"] >= 5.8 and found["gap_ms"] <= 60


def test_silence_forgets_what_waits():
    found = scene("silence")
    assert found["before"] > 2000 and found["forgotten"] < 100 and found["again"] > 2000


def test_listen_opens_and_ends_the_recording():
    found = scene("listen")
    assert found["heard_at_all"] and found["open"] == [1, 1]
    assert found["closed"] == 0 and found["after"] == 0             # the recording is ended, not only thrown away
    assert found["roles"] == 0                                      # a role could silence the PC's other programs
    assert found["reopened"] == [1, True, [40]]                     # and the slow rate stayed
    (normal, sizes), (slow, smaller) = found["rates"]
    assert 45 <= normal <= 55 and sizes == [60] and 45 <= slow <= 55 and smaller == [40]
    assert found["end"] == [0, 0, 0]                                # closed for good, and nobody was "gone"


@pytest.mark.parametrize("device,speaking", [("mic", True), ("speaker", True), ("speaker", False)])
def test_a_device_that_goes_ends_the_chain_and_nothing_of_another_is_sent(device, speaking):
    found = scene("unplugged", device=device, speaking=speaking)
    assert found["gone"] == ["device"] and found["within"] <= 1
    assert found["before"] > 40 and found["loudest"] < 100          # a tone sounds where the server moved the stream
    assert found["left"] == [0, 0]


def test_a_device_that_the_server_does_not_know_is_never_swapped_for_another():
    assert scene("missing") == {"mic": ["device"], "mic_left": [0, 0], "speaker": ["device"], "speaker_left": [0, 0]}


def test_available_and_a_part_that_is_not_there():
    assert scene("parts") == {"whole": True, "without_one": False, "gone": ["failed"]}


def test_a_late_answer_of_the_sound_server_costs_nothing_of_the_room():
    found = scene("busy")                       # a lost piece moves the echo against its reference: it comes back
    assert found["frames"] > 100 and found["step_ms"] <= 30, found
    # nobody knows that here: after a pause this long the canceller is told that a piece may be missing
    assert 50 in found["told"] and 1 not in found["told"], found    # the first frame is no late one


def test_the_room_refuses_a_sound_server_that_is_not_its_own():
    done = subprocess.run(["/usr/bin/python3", "-I", "-B", str(ROOM), "elsewhere"], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode != 0 and "nothing is played" in done.stderr


# an error as a part of the chain sends it; no part of it opens a device, so no sound server is asked for anything
BROKEN = """
import sys
sys.path.insert(0, sys.argv[1])
from vpc.talk import chain
chain.Gst.init(None)
line = chain.Chain("mic", "speaker", None, lambda reason: None)
line._speaker = pipe = chain.Gst.parse_launch("appsrc name=in ! fakesink")
pipe.get_bus().add_signal_watch()
error = chain.GLib.Error.new_literal(chain.Gst.StreamError.quark(), "Internal data stream error.", 1)
line._broke(None, chain.Gst.Message.new_error(pipe.get_by_name("in"), error,
                                              "a.c(1): f ():\\nstreaming stopped, reason not-negotiated (-4)"), pipe)
"""


def test_the_log_says_which_part_broke_and_what_it_said():
    done = subprocess.run(["/usr/bin/python3", "-I", "-B", "-c", BROKEN, str(ROOM.parents[4])], capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-3000:]
    assert ("vpc-talk: sound: appsrc: Internal data stream error. (streaming stopped, reason not-negotiated (-4))"
            in done.stderr), done.stderr[-3000:]


def pcm(value: int, samples: int = 320) -> bytes:
    return value.to_bytes(2, "little", signed=True) * samples


def test_the_reference_is_cut_at_any_place_and_silent_where_nothing_was_played():
    played = Played()
    played.put(100, pcm(1))
    played.put(420, pcm(2))
    assert played.take(0) == pcm(0, 100) + pcm(1, 220)
    assert played.take(320) == pcm(1, 100) + pcm(2, 220)
    assert played.take(640) == pcm(2, 100) + pcm(0, 220)
    assert played.take(960) == pcm(0)


def test_a_loudspeaker_that_goes_back_plays_over_what_it_had():
    played = Played()
    for place in (0, 320, 640, 960):
        played.put(place, pcm(1))
    played.put(320, pcm(2))                                         # its times moved back
    played.put(640, pcm(2))
    assert [played.take(place) for place in (320, 640, 960)] == [pcm(2), pcm(2), pcm(0)]


def test_a_stream_goes_on_piece_after_piece_until_its_time_says_otherwise():
    stream = Stream()
    assert stream.place(1_000_000_000, 320) == 16000
    assert stream.place(1_020_500_000, 320) == 16320                # half a millisecond late: right after the other
    assert stream.place(1_001_000_000, 320) == 16640                # up to 40 ms either way
    assert stream.place(2_000_000_000, 320) == 32000                # a real gap


def test_the_loudspeaker_s_stream_moves_only_when_its_times_have_differed_for_a_second():
    stream = Stream(SINK_WAIT)
    frame = 20_000_000                                              # ns
    assert stream.place(1_000_000_000, 320) == 16000
    late = [stream.place(1_100_000_000 + n * frame, 320) for n in range(1, 26)]     # 100 ms late for half a second
    assert late == list(range(16320, 24320, 320))
    assert stream.place(1_520_000_000, 320) == 24320                # in time again: the loudspeaker never moved
    for_good = [stream.place(1_640_000_000 + n * frame, 320) for n in range(60)]
    assert for_good[:50] == list(range(24640, 40640, 320))          # a second in which it plays on in line
    assert for_good[50:] == list(range(42240, 45440, 320))          # and then where the times say
