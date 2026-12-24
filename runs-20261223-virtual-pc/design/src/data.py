"""Made-up but believable figures. Seconds are written once and used by all pages, so that Home and Overview tell the same story."""
from __future__ import annotations

import math


def wave(base: float, swing: float, seed: float, peaks: dict[int, float] | None = None, n: int = 60) -> list[float]:
    out = []
    for i in range(n):
        v = base + swing * (0.6 * math.sin(i * 0.31 + seed) + 0.5 * math.sin(i * 0.83 + seed * 2.1) + 0.35 * math.sin(i * 1.9 + seed * 0.7))
        for at, high in (peaks or {}).items():
            v += high * math.exp(-((i - at) ** 2) / 6)
        out.append(max(0.2, v))
    return out


def ending(values: list[float], last: float) -> list[float]:
    """The curve ends at the number that stands above it."""
    shift = last - values[-1]
    return [max(0.0, v + shift * (i / (len(values) - 1)) ** 3) for i, v in enumerate(values)]


FIGURES = {
    "mercy": {"cpu": 12, "ram": 14, "ram_of": 30, "down": "2.1", "up": "0.3", "ms": 182, "temp": 41,
              "cpu_60": ending(wave(13, 4, 1.2, {17: 22, 18: 14, 44: 9}), 12), "ram_60": ending(wave(45, 1.2, 0.4, {30: 3}), 47),
              "down_60": ending(wave(1.6, 0.8, 2.2, {12: 3.1, 39: 1.8}), 2.1), "up_60": ending(wave(0.35, 0.15, 0.9, {40: 0.8}), 0.3)},
    "girni": {"cpu": 34, "ram": 71, "ram_of": 125, "down": "11.4", "up": "6.2", "ms": 171, "temp": 58,
              "cpu_60": ending(wave(34, 7, 3.1, {8: 14, 33: 11, 52: 9}), 34), "ram_60": ending(wave(56, 0.8, 1.7), 57),
              "down_60": ending(wave(10.6, 1.7, 0.3, {21: 3.2, 47: 2.3}), 11.4), "up_60": ending(wave(5.9, 0.7, 2.6, {25: 1.6}), 6.2)},
}
