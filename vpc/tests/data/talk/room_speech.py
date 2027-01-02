"""Speech, tones and levels for the tests of the talk; the speech is the announcements that ALSA ships. No `gi` and
nothing but the standard library: the tests and the helper under /usr/bin/python3 both read it."""
import array
import math
import operator
import wave

RATE = 16000
HIS = ("Front_Center", "Rear_Left", "Side_Right")           # his words and the room's are different ones
ROOM = ("Front_Left", "Rear_Right", "Side_Left")


def rms(samples) -> float:
    return math.sqrt(sum(map(operator.mul, samples, samples)) / max(1, len(samples)))


def db(samples, against) -> float:
    """How much louder `samples` are than `against`."""
    return 20 * math.log10(max(rms(samples), 1e-3) / max(rms(against), 1e-3))


def clip(value: float) -> int:
    return max(-32768, min(32767, round(value)))


def speech(names, level: float) -> array.array:
    """These words once at 16 kHz, at this root mean square."""
    samples = array.array("h")
    for name in names:
        with wave.open(f"/usr/share/sounds/alsa/{name}.wav") as file:
            samples.frombytes(file.readframes(file.getnframes()))
    down = [sum(samples[at:at + 3]) / 3 for at in range(0, len(samples) - 2, 3)]        # they are 48 kHz mono
    gain = level / rms(down)
    return array.array("h", (clip(one * gain) for one in down))


def tone(seconds: float, hertz: float, pulsed: bool) -> array.array:
    """A sine; pulsed 300 ms on and 200 ms off, because noise removal takes a steady one away."""
    return array.array("h", (int(8000 * math.sin(2 * math.pi * hertz * at / RATE))
                             if not pulsed or at % (RATE // 2) < RATE * 3 // 10 else 0
                             for at in range(round(seconds * RATE))))


def onset(ear, after: float) -> float:
    """When the first loud sample after `after` came to the ear."""
    for at, data in list(ear.pieces):
        samples = array.array("h", data)
        loud = next((place for place, one in enumerate(samples) if abs(one) > 1000), None)
        if at > after and loud is not None:
            return at - (len(samples) - loud) / RATE
    raise AssertionError("it was never heard")


def pitch(samples) -> float:
    """Hertz, from the rising crossings of the loud stretches, their edges left out."""
    rising = loud = 0
    for start in range(160, len(samples) - 320, 160):
        piece = samples[start - 1:start + 160]          # with the sample before, or a crossing between two is lost
        if min(rms(samples[at:at + 160]) for at in (start - 160, start, start + 160)) > 2000:
            rising += sum(1 for a, b in zip(piece, piece[1:]) if a < 0 <= b)
            loud += 160
    return rising * RATE / max(1, loud)


def timeline(names, level: float, seconds: float, spans) -> array.array:
    """Silence, and the words over and over in each (from, to) of `spans`, in seconds."""
    words, out = speech(names, level), array.array("h", bytes(2 * round(seconds * RATE)))
    for start, end in spans:
        first, last = round(start * RATE), round(end * RATE)
        out[first:last] = array.array("h", (words[at % len(words)] for at in range(last - first)))
    return out
