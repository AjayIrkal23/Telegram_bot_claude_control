"""Measures every pair of colours that carries text or a shape: python3 contrast.py   Prints a table for DESIGN-APP.md and fails below the limits."""
from __future__ import annotations

import sys


def rgb(h: str) -> list[int]:
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a: str, b: str, share_b: float) -> str:
    """color-mix(in srgb, a (1 - share), b share)"""
    return "#" + "".join(f"{round(x * (1 - share_b) + y * share_b):02x}" for x, y in zip(rgb(a), rgb(b)))


def light(h: str) -> float:
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in rgb(h)))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a: str, b: str) -> float:
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


THEMES = {
    "light": {"page": "#e8edf6", "card": "#ffffff", "text": "#0b1a3f", "hint": "#4f5b7a", "link": "#2e50a0", "danger": "#b3261e"},
    "dark": {"page": "#081024", "card": "#141f3d", "text": "#eef2fb", "hint": "#a3aecb", "link": "#a4bcff", "danger": "#ff8a80"},
}
PCS = {"mercy": ("#5b4bd6", "#ffffff", {"light": "#5141c4", "dark": "#a99bff"}), "girni": ("#f29a1f", "#1f1400", {"light": "#9a5300", "dark": "#ffb454"})}
INK = {"ink-text": "#e6ebf7", "ink-hint": "#97a3c0", "red": "#ff8a80", "green": "#7fd8a4", "yellow": "#f2cc7a", "blue": "#8fb4ff", "magenta": "#d3a6ff", "cyan": "#7ed3e6"}

rows: list[tuple[str, float, float]] = []
for theme, t in THEMES.items():
    soft_card, soft_page = mix(t["card"], t["text"], 0.08), mix(t["page"], t["text"], 0.08)
    for ink in ("text", "hint", "link", "danger"):
        worst = min(ratio(t[ink], g) for g in (t["card"], t["page"], soft_card, soft_page))
        rows.append((f"{theme}: {ink} on card / worst of card, page and soft", ratio(t[ink], t["card"]), worst))
    for pc, (fill, on, line) in PCS.items():
        tint = mix(t["card"], line[theme], 0.12) if theme == "light" else mix(mix(t["card"], t["text"], 0.09), line[theme], 0.09)
        track = mix(t["card"], line[theme], 0.22)
        rows.append((f"{theme}: {pc} line on card / on its tint", ratio(line[theme], t["card"]), ratio(line[theme], tint)))
        rows.append((f"{theme}: {pc} text / hint on its tint", ratio(t["text"], tint), ratio(t["hint"], tint)))
        rows.append((f"{theme}: {pc} lit lamp against the unlit (3 is enough)", ratio(line[theme], track), 9))
for pc, (fill, on, _) in PCS.items():
    rows.append((f"{pc}: text / hint on the painted head", ratio(on, fill), ratio(mix(fill, on, 0.84), fill)))
for name, colour in INK.items():
    rows.append((f"terminal: {name} on ink / on raised ink", ratio(colour, "#0a1226"), ratio(colour, "#17223f")))
rows.append(("white on brand blue / on navy", ratio("#ffffff", "#2e50a0"), ratio("#ffffff", "#0b1a3f")))

bad = 0
for name, a, b in rows:
    limit = 3 if "3 is enough" in name else 4.5
    fail = min(a, b) < limit
    bad += fail
    print(f"| {name} | {a:.1f} | {'' if b == 9 else f'{b:.1f}'} |{'  <-- BELOW' if fail else ''}")
sys.exit(bool(bad))
