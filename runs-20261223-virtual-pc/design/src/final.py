"""The icon set of the chosen logo, "The switch": python3 -B final.py   Writes design/logo/final/."""
from __future__ import annotations

import re
import subprocess

from kit import PCS, TABLER
from logos import OUT, letters, lockup, placed, svg
from marks import BLUE, NAVY, switch

FINAL = OUT / "final"
WHITE = switch("#fff")


def ground(colour: str, rounded: bool) -> str:
    return f'<rect width="512" height="512"{" rx=" + chr(34) + "116" + chr(34) if rounded else ""} fill="{colour}"/>'


def pc_icon(pc: str) -> str:
    """The mark of a PC with its letter, for its notifications and its shortcut."""
    spec = PCS[pc]
    fill, ink, letter = spec["line"]["fill"], spec["line"]["on-fill"], spec["letter"]
    size = 300
    _, end = letters(letter, 0, 0, size, 800, 0)
    outline, _ = letters(letter, 256 - end / 2, 256 + size * 0.334, size, 800, 0)
    shape = f'<circle cx="256" cy="256" r="240" fill="{fill}"/>' if spec["shape"] == "circle" else f'<rect x="28" y="28" width="456" height="456" rx="64" fill="{fill}"/>'
    return svg(512, 512, f'{shape}<path fill="{ink}" d="{outline}"/>', pc)


def shortcut(name: str, title: str) -> str:
    drawing = re.sub(r"<!--.*?-->|<svg[^>]*>|</svg>|\n", "", (TABLER / "outline" / f"{name}.svg").read_text(), flags=re.S)
    return svg(512, 512, f'<circle cx="256" cy="256" r="240" fill="{BLUE}"/><g transform="translate(124 124) scale(11)" fill="none" stroke="#fff" '
                         f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{drawing}</g>', title)


FILES = {
    "icon.svg": svg(512, 512, ground(BLUE, True) + f'<g id="marks">{placed(WHITE, 512 * 0.62, 512)}</g>'),   # prebuild.mjs of the app looks for this id
    "icon-full.svg": svg(512, 512, ground(BLUE, False) + placed(WHITE, 512 * 0.55, 512)),
    "favicon.svg": svg(96, 96, "<style>path{fill:#2E50A0}@media (prefers-color-scheme:dark){path{fill:#fff}}</style>" + switch(BLUE, small=True)),
    "badge.svg": svg(96, 96, switch("#fff", small=True)),
    "mark-light.svg": svg(96, 96, switch(BLUE)),
    "mark-dark.svg": svg(96, 96, WHITE),
    "mark-off.svg": svg(96, 96, switch(BLUE, on=False)),
    "name-light.svg": lockup(switch, BLUE, "", NAVY),
    "name-dark.svg": lockup(switch, "#fff", "", "#fff"),
    "telegram-about.svg": svg(640, 360, f'<rect width="640" height="360" fill="{BLUE}"/><g transform="translate(128 119) scale(1.27)">'
                              + re.sub(r"<svg[^>]*>|<title>.*?</title>|</svg>\n?", "", lockup(switch, "#fff", "", "#fff")) + "</g>"),
    "mercy.svg": pc_icon("mercy"), "girni.svg": pc_icon("girni"),
    "screen.svg": shortcut("device-desktop", "Screen"), "terminal.svg": shortcut("terminal-2", "Terminal"),
}
PNGS = [("icon-192", "icon", 192), ("icon-512", "icon", 512), ("maskable-512", "icon-full", 512), ("apple-180", "icon-full", 180),
        ("telegram-640", "icon-full", 640), ("favicon-16", "favicon", 16), ("favicon-32", "favicon", 32), ("badge-96", "badge", 96),
        ("mercy-192", "mercy", 192), ("girni-192", "girni", 192), ("screen-192", "screen", 192), ("terminal-192", "terminal", 192)]

if __name__ == "__main__":
    FINAL.mkdir(parents=True, exist_ok=True)
    for name, text in FILES.items():
        (FINAL / name).write_text(text)
    for name, source, size in PNGS:
        subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), FINAL / f"{source}.svg", "-o", FINAL / f"{name}.png"], check=True)
    subprocess.run(["rsvg-convert", FINAL / "telegram-about.svg", "-o", FINAL / "telegram-about.png"], check=True)
    for tone in ("light", "dark"):
        subprocess.run(["rsvg-convert", "-w", "1200", FINAL / f"name-{tone}.svg", "-o", FINAL / f"name-{tone}.png"], check=True)
