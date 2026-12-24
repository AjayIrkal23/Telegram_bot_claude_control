"""Writes the files of the three logos: python3 logos.py   (needs fonttools with brotli, and rsvg-convert for the PNGs)."""
from __future__ import annotations

import subprocess
from functools import cache
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from marks import BLUE, MARKS, NAVY, PALE, SHADE

OUT = Path(__file__).resolve().parent.parent / "logo"
FONT = Path("/home/mercy/.cache/bot-next/vpc/web/node_modules/@fontsource-variable/atkinson-hyperlegible-next/files/"
            "atkinson-hyperlegible-next-latin-wght-normal.woff2")


@cache
def face(weight: int) -> TTFont:
    return instantiateVariableFont(TTFont(FONT), {"wght": weight})


def letters(text: str, x: float, y: float, size: float, weight: int = 700, track: float = -0.012) -> tuple[str, float]:
    """The text as one outline whose baseline stands at y, and the x where it ends."""
    font = face(weight)
    glyphs, names, scale = font.getGlyphSet(), font.getBestCmap(), size / font["head"].unitsPerEm
    pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    for char in text:
        glyph = glyphs[names[ord(char)]]
        glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
        x += glyph.width * scale + track * size
    return pen.getCommands(), x


def svg(width: float, height: float, body: str, title: str = "Docketrun Assist") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" role="img" aria-label="{title}">'
            f"<title>{title}</title>{body}</svg>\n")


def placed(mark: str, size: float, field: float) -> str:
    """The 96-field of a mark, centred on a square of `field`."""
    edge = (field - size) / 2
    return f'<g transform="translate({edge:g} {edge:g}) scale({size / 96:g})">{mark}</g>'


def lockup(draw, ink: str, soft: str, name: str) -> str:
    """The mark and the name in two lines, as high as the mark."""
    first, a = letters("Docketrun", 108, 43, 43)
    second, b = letters("Assist", 108, 84, 43)
    return svg(max(a, b) + 6, 96, f'{draw(ink, soft)}<path fill="{name}" d="{first}{second}"/>')


def files(key: str) -> dict[str, str]:
    draw, _ = MARKS[key]
    white = draw("#fff", PALE if key != "1-switch" else "")
    share = {"1-switch": 0.62, "2-eye": 0.66, "3-steps": 0.62}[key]
    return {
        "icon": svg(512, 512, f'<rect width="512" height="512" rx="116" fill="{BLUE}"/>{placed(white, 512 * share, 512)}'),
        "icon-full": svg(512, 512, f'<rect width="512" height="512" fill="{BLUE}"/>{placed(white, 512 * share * 0.88, 512)}'),
        "mark": svg(96, 96, draw(BLUE, SHADE)),
        "mark-dark": svg(96, 96, white),
        "mark-one-colour": svg(96, 96, draw("#000")),
        "favicon": svg(96, 96, draw(BLUE, small=True)),
        "badge": svg(96, 96, draw("#fff", small=True)),
        "name": lockup(draw, BLUE, SHADE, NAVY),
        "name-dark": lockup(draw, "#fff", PALE if key != "1-switch" else "", "#fff"),
        "name-one-colour": lockup(draw, "#000", "", "#000"),
    }


def main() -> None:
    for key in MARKS:
        home = OUT / key
        home.mkdir(parents=True, exist_ok=True)
        for name, text in files(key).items():
            (home / f"{name}.svg").write_text(text)
        for name, source, size in (("icon-512", "icon", 512), ("icon-192", "icon", 192), ("maskable-512", "icon-full", 512),
                                   ("apple-180", "icon-full", 180), ("telegram-640", "icon-full", 640), ("badge-96", "badge", 96),
                                   ("favicon-32", "favicon", 32), ("favicon-16", "favicon", 16)):
            subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), home / f"{source}.svg", "-o", home / f"{name}.png"], check=True)


if __name__ == "__main__":
    main()
