"""What happens in the private room of `room.py`: each function is one scene with the real chain in it, and returns what
was measured. Runs under /usr/bin/python3."""
import array
import random
import time

from vpc.talk import chain
from vpc.tests.data.talk import room
from vpc.tests.data.talk.room_speech import HIS, ROOM, onset, pitch, rms, timeline, tone


class Conversation:
    """The chain with what it says: each packet of the room with its time, and why it ended."""

    def __init__(self, mic="mic", speaker="speaker"):
        self.sent, self.gone = [], []
        self.chain = chain.Chain(mic, speaker, lambda packet: self.sent.append((time.monotonic(), packet)),
                                 lambda reason: self.gone.append((time.monotonic(), reason)))


class Speaking:
    """His packets, fed to the chain at their time."""

    def __init__(self, talk: Conversation, packets: list, first: int = 1):
        self.talk, self.waiting, self.number, self.began = talk, list(packets), first, time.monotonic()

    def __call__(self):
        while self.waiting and time.monotonic() >= self.began:
            self.talk.chain.play(self.number, self.waiting.pop(0))
            self.number, self.began = self.number + 1, self.began + 0.02


def talk(folder, gain, him, voice, windows, seconds, room_level=3000):
    """A whole conversation; for each window (from, to in seconds) the level of what is sent and of what the raw
    microphone hears. gain 0: a headset."""
    packets = room.encode(timeline(HIS, 3000, seconds, him))
    path = room.echo_path(gain) if gain else None
    people = room.voice(folder, timeline(ROOM, room_level, seconds, voice), "room")
    ear, line = room.Ear("mic"), Conversation()
    line.chain.start()
    line.chain.listen(True)
    room.run(0.5)
    began, before = time.monotonic(), len(line.sent)
    people()
    room.run(seconds + 0.3, Speaking(line, packets))
    line.chain.close()
    heard = room.decode([packet for _, packet in line.sent])
    result = {"gone": [reason for _, reason in line.gone], "packets": len(line.sent) - before,
              "sizes": sorted({len(packet) for _, packet in line.sent}), "path": bool(path)}
    for name, (start, end) in windows.items():
        sent = array.array("h")
        for (at, _), samples in zip(line.sent, heard):
            if start <= at - began < end:
                sent.extend(samples)
        result[name] = [rms(sent), rms(ear.between(began + start, began + end))]
    return result


def ear(folder):
    """His pulsed tone, from the app to the air of the room."""
    packets = room.encode(tone(3, 1000, True))
    room.echo_path(1.0)
    listener, line = room.Ear("mic"), Conversation()
    line.chain.start()
    room.run(0.5)
    began = time.monotonic()
    room.run(3.5, Speaking(line, packets))
    return {"late": onset(listener, began) - began, "hertz": pitch(listener.between(began, began + 3.5))}


def mouth(folder):
    """A pulsed tone in the room, into packets."""
    people, line = room.voice(folder, tone(3, 1000, True), "room"), Conversation()
    listener = room.Ear("mic")
    line.chain.start()
    line.chain.listen(True)
    room.run(1)
    began = time.monotonic()
    people()
    room.run(3.5)
    heard = room.decode([packet for _, packet in line.sent])
    first = next(at for (at, _), samples in zip(line.sent, heard) if at > began and rms(samples) > 1000)
    after = array.array("h", b"".join(samples.tobytes() for (at, _), samples in zip(line.sent, heard) if at > began))
    return {"late": first - onset(listener, began), "hertz": pitch(after)}       # from the tone in the air


def jitter(folder):
    """His packets come up to 40 ms late, in their order, and one in twenty never does."""
    packets = room.encode(tone(6, 500, False))
    listener, line = room.Ear("speaker.monitor"), Conversation()
    line.chain.start()
    room.run(0.5)
    chance, began, due = random.Random(3), time.monotonic(), 0.0
    queue = []
    for number, packet in enumerate(packets, 1):
        due = max(due, number * 0.02 + chance.uniform(0, 0.04))
        if chance.random() >= 0.05:
            queue.append((began + due, number, packet))
    lost = len(packets) - len(queue)

    def arrive():
        while queue and time.monotonic() >= queue[0][0]:
            line.chain.play(*queue.pop(0)[1:])
    room.run(6.6, arrive)
    heard = listener.between(began, began + 7)
    loud = [rms(heard[at:at + 80]) > 1500 for at in range(0, len(heard) - 80, 80)]        # pieces of 5 ms
    first, last = loud.index(True), len(loud) - loud[::-1].index(True)
    longest = run = 0
    for one in loud[first:last]:
        run = 0 if one else run + 1
        longest = max(longest, run)
    return {"gap_ms": longest * 5, "heard_s": (last - first) * 0.005, "lost": lost}


def silence(folder):
    """A second and a half of sound comes at once; then it is forgotten, and later sound is heard again."""
    packets = room.encode(tone(1.5, 500, False))
    listener, line = room.Ear("speaker.monitor"), Conversation()
    line.chain.start()
    room.run(0.5)
    for number, packet in enumerate(packets, 1):
        line.chain.play(number, packet)
    room.run(0.4)
    line.chain.silence()
    forgotten = time.monotonic()
    room.run(1.3)
    again = time.monotonic()
    room.run(1.2, Speaking(line, packets[:40], first=200))
    return {"before": rms(listener.between(forgotten - 0.15, forgotten - 0.05)),
            "forgotten": rms(listener.between(forgotten + 0.1, forgotten + 1.3)),
            "again": rms(listener.between(again + 0.2, again + 0.7))}


def busy(folder):
    """One buffer of the microphone is looked at 150 ms late, as when the sound server, asked for the microphone's
    name, answers late: how much later each frame was recorded than the one before it, and after how many the canceller
    was told that sound may be missing."""
    recorded, looked, told = [], [], []
    sample, frame = chain.Chain._sample, chain.Chain._frame
    chain.echo.Echo.lost = lambda self: told.append(len(recorded))

    def late(self, sink, pipe):
        looked.append(None)
        if len(looked) == 50:
            time.sleep(0.15)
        return sample(self, sink, pipe)

    def noted(self, pipe, heard, when, data):
        recorded.append(when)
        frame(self, pipe, heard, when, data)

    chain.Chain._sample, chain.Chain._frame = late, noted
    line = Conversation()
    line.chain.start()
    line.chain.listen(True)
    room.run(2.5)
    line.chain.close()
    return {"frames": len(recorded), "told": told, "step_ms": max(b - a for a, b in zip(recorded, recorded[1:])) / 1e6}


def streams(kind: str) -> list[str]:
    """The chain's own streams of one kind (`source-outputs`, `sink-inputs`), with their properties."""
    listing = room.pactl("list", kind)
    return [block for block in listing.split("\n\n") if 'application.name = "docketrun-assist"' in block]


def listen(folder):
    line, seen = Conversation(), {}
    line.chain.start()
    line.chain.listen(True)
    room.run(1)
    seen["heard_at_all"] = bool(line.sent)
    seen["roles"] = sum("media.role" in one for one in streams("source-outputs") + streams("sink-inputs"))
    seen["open"] = [len(streams("source-outputs")), len(streams("sink-inputs"))]
    sizes = []
    for kbit in (24, 16):
        line.chain.rate(kbit)
        room.run(0.2)
        del line.sent[:]
        room.run(1)
        sizes.append([len(line.sent), sorted({len(packet) for _, packet in line.sent})])
    line.chain.listen(False)
    room.run(0.3)
    seen["closed"] = len(streams("source-outputs"))
    del line.sent[:]
    room.run(0.5)
    seen["after"] = len(line.sent)
    line.chain.listen(True)
    room.run(0.8)
    seen["reopened"] = [len(streams("source-outputs")), bool(line.sent),
                        sorted({len(packet) for _, packet in line.sent})]
    line.chain.close()
    line.chain.listen(True)
    line.chain.start()
    room.run(0.5)
    seen["end"] = [len(streams("source-outputs")), len(streams("sink-inputs")), len(line.gone)]
    return seen | {"rates": sizes}


def unplugged(folder, device, speaking=True):
    """The microphone or the loudspeaker goes while a tone sounds on the device to which the server moves the stream.
    speaking False: he says nothing yet, so the loudspeaker has no stream."""
    other = room.voice(folder, tone(8, 700, False), "out")
    his = room.encode(tone(4, 500, False)) if speaking else []
    line = Conversation()
    line.chain.start()
    line.chain.listen(True)
    other()
    speak = Speaking(line, his)
    room.run(1.5, speak)
    module = "module-remap-source" if device == "mic" else "module-null-sink\tsink_name=speaker"
    number = next(one.split("\t")[0] for one in room.pactl("list", "short", "modules").splitlines() if module in one)
    before, began = len(line.sent), time.monotonic()
    room.pactl("unload-module", number)
    room.run(2, speak)
    heard = room.decode([packet for _, packet in line.sent])
    return {"gone": [reason for _, reason in line.gone], "within": line.gone[0][0] - began if line.gone else None,
            "before": before, "loudest": max((rms(samples) for samples in heard), default=0),
            "left": [len(streams("source-outputs")), len(streams("sink-inputs"))]}


def missing(folder):
    """Names that the sound server does not know: nothing is opened, also not another device instead."""
    result = {}
    for name, line in (("mic", Conversation(mic="nothing")), ("speaker", Conversation(speaker="nothing"))):
        line.chain.start()
        line.chain.listen(True)
        room.run(0.5)
        result[name] = [reason for _, reason in line.gone]
        result[f"{name}_left"] = [len(streams("source-outputs")), len(streams("sink-inputs"))]
    return result


def parts(folder):
    whole = chain.available()
    real = room.Gst.ElementFactory.find
    room.Gst.ElementFactory.find = lambda name: None if name == "audiobuffersplit" else real(name)
    result = {"whole": whole, "without_one": chain.available()}
    # a part that goes missing after all: the chain says so instead of raising
    chain.SPEAKER, line = "there-is-no-such-element ! fakesink", Conversation()
    line.chain.start()
    room.run(0.3)
    return result | {"gone": [reason for _, reason in line.gone]}


def elsewhere(folder):
    """The check before the first sound, asked about a server that is not this room's."""
    room.private(f"{folder}-of-somebody-else")
    return {}
