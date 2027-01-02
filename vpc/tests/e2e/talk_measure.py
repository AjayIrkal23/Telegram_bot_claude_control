"""What the end-to-end test of talking measures in the sound that it heard (16 kHz): how loud a tone is, whether it
stands out of its neighbours, and how much later it is heard at one place than at another."""
import math

from talk_sound import RATE

STEP = RATE // 100          # 10 ms


def level(samples, hertz: int) -> float:
    """The amplitude of this frequency (Goertzel through a Hann window)."""
    count = len(samples)
    turn = 2 * math.cos(2 * math.pi * hertz / RATE)
    one = two = 0.0
    for at, value in enumerate(samples):
        one, two = value * (1 - math.cos(2 * math.pi * at / count)) + turn * one - two, one
    return math.sqrt(max(0.0, one * one + two * two - turn * one * two)) * 2 / count


def envelope(samples, hertz: int) -> list[float]:
    """The level over time: one figure each 10 ms, taken from 20 ms."""
    return [level(samples[at:at + 2 * STEP], hertz) for at in range(0, len(samples) - 2 * STEP, STEP)]


def loudest(samples, hertz: int) -> tuple[float, float]:
    """(amplitude, dB above the neighbours 200 Hz to both sides) of the 100 ms in which the tone is loudest."""
    window = 10 * STEP
    parts = [samples[at:at + window] for at in range(0, len(samples) - window, 3 * STEP)]
    best = max(parts, key=lambda part: level(part, hertz))
    own, beside = level(best, hertz), max(level(best, hertz - 200), level(best, hertz + 200))
    return own, 20 * math.log10(max(own, 1e-9) / max(beside, 1e-9))


def _loud(envelope: list[float]) -> list[bool]:
    top = sorted(envelope)[len(envelope) * 19 // 20]
    return [value > top / 2 for value in envelope]


def delay(said: list[float], heard: list[float], most: float) -> tuple[float, float]:
    """(seconds, share 0..1): the shift of 0..`most` seconds at which `heard` follows `said` best, and the share of
    what is loud in `heard` that was loud in `said` that much before. Lost words leave the share high; a wrong shift
    does not (with these pulses at most 0.59 over 20 s, and 0.75 over 10 s). Both are envelopes that begin at the same
    time; `heard` is `most` seconds longer."""
    count = len(said)
    mean = sum(said) / count
    own = [value - mean for value in said]
    best = (0.0, -1.0)
    for shift in range(int(most * 100) + 1):
        part = heard[shift:shift + count]
        if len(part) < count:
            break
        other = sum(part) / count
        moved = [value - other for value in part]
        scale = math.sqrt(sum(one * one for one in own) * sum(one * one for one in moved))
        alike = sum(one * two for one, two in zip(own, moved)) / scale if scale else 0.0
        if alike > best[1]:
            best = (shift / 100, alike)
    there = _loud(heard[round(best[0] * 100):round(best[0] * 100) + count])
    return best[0], sum(one and two for one, two in zip(_loud(said), there)) / max(1, sum(there))
