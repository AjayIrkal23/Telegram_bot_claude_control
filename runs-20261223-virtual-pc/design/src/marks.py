"""The three marks as geometry. Every mark sits on a 96 x 96 field, `ink` is its colour, `soft` a second tone of it."""
from __future__ import annotations

import math

BLUE, SHADE, NAVY, PALE = "#2E50A0", "#183870", "#0B1A3F", "#A9BDF0"


def at(cx: float, cy: float, r: float, deg: float) -> str:
    a = math.radians(deg)
    return f"{cx + r * math.cos(a):.2f} {cy + r * math.sin(a):.2f}"


def switch(ink: str, soft: str = "", small: bool = False, on: bool = True) -> str:
    """A square and a circle make a D. Its round hole is the knob of a switch: right is on, left is off."""
    top, bottom, left, corner = (12, 84, 7, 6) if not small else (10, 86, 4, 5)
    half = (bottom - top) / 2
    cx, cy = (53 if not small else 54), 48
    hole = 19 if not small else 21
    x = cx if on else left + half
    body = (f"M{left + corner} {top}H{cx}a{half:g} {half:g} 0 0 1 0 {bottom - top}H{left + corner}"
            f"a{corner} {corner} 0 0 1-{corner}-{corner}V{top + corner}a{corner} {corner} 0 0 1 {corner}-{corner}z")
    knob = f"M{x:g} {cy - hole}a{hole} {hole} 0 1 0 0 {2 * hole}a{hole} {hole} 0 0 0 0-{2 * hole}z"
    return f'<path fill="{ink}" fill-rule="evenodd" d="{body}{knob}"/>'


KITE = "M0 0L45 16.6L24.6 24.6L16.6 45Z"


def eye(ink: str, soft: str = "", small: bool = False) -> str:
    """The iris from the O of the wordmark; its pupil has become a pointer. `soft` paints two of the blades."""
    cx = cy = 42 if not small else 40
    big, thick, size, gap = (36, 13, 1.06, 12) if not small else (36, 15, 1.14, 13)
    r = big - thick
    key = f"eye-{'small' if small else 'large'}-{(ink + soft).replace('#', '')}"
    kite = f'transform="translate({cx - 1} {cy - 1}) scale({size})" d="{KITE}" stroke-linejoin="round"'
    blades = ""
    if soft:
        for start, end in ((-112, -22), (128, 218)):
            blades += (f'<path fill="{soft}" d="M{at(cx, cy, big, start)}A{big} {big} 0 0 1 {at(cx, cy, big, end)}'
                       f'L{at(cx, cy, r, end)}C{at(cx, cy, r + 4, end - 30)} {at(cx, cy, big - 3, start + 34)} {at(cx, cy, big, start)}Z"/>')
    return (f'<mask id="{key}" maskUnits="userSpaceOnUse" x="0" y="0" width="96" height="96"><path fill="#fff" d="M0 0h96v96H0z"/>'
            f'<path {kite} fill="#000" stroke="#000" stroke-width="{gap}"/></mask>'
            f'<g mask="url(#{key})"><circle cx="{cx}" cy="{cy}" r="{big - thick / 2}" fill="none" stroke="{ink}" stroke-width="{thick}"/>{blades}</g>'
            f'<path {kite} fill="{ink}" stroke="{ink}" stroke-width="3.5"/>')


def steps(ink: str, soft: str = "", small: bool = False) -> str:
    """The pixels that climb out of the wordmark climb on to an A for Assist. The bar of the A is a cursor."""
    count, size, run, left, bottom, leg = (4, 18, 11, 6, 84, 19) if not small else (3, 25, 14, 4, 86, 23)
    top = bottom - count * size
    pixels = "".join(f"M{left + run * i} {bottom - size * (i + 1)}h{size}v{size}h-{size}z" for i in range(count))
    start = left + run * (count - 1)
    right = 96 - left
    slope = (right - leg - start) / (bottom - top)
    high, y = (12, 60) if not small else (13, 64)
    from_x = left + run * (1 if y < bottom - size else 0) + size
    to_x = start + slope * (y - top)
    gap = 5.5 if not small else 6
    cursor = f"M{from_x + gap:.2f} {y}H{to_x - gap:.2f}V{y + high}H{from_x + gap:.2f}z"
    return (f'<path fill="{ink}" d="{pixels}M{start} {top}h{leg}L{right} {bottom}h-{leg}z"/>'
            f'<path fill="{soft or ink}" d="{cursor}"/>')


MARKS = {
    "1-switch": (switch, "The switch"),
    "2-eye": (eye, "The eye"),
    "3-steps": (steps, "The steps"),
}
