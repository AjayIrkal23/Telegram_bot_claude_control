"""Draws the signs of the PCs and the two shortcuts for notifications and the manifest: python3 signs.py   Writes ../signs/*.svg, `node signs.mjs` makes the PNG
Full squares: a phone cuts them to its own shape, so everything stands inside the inner 66 percent."""
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "signs"
OUT.mkdir(exist_ok=True)
INK, GROUND = "#ebecee", "#17181a"
font = instantiateVariableFont(TTFont(HERE / "assets/fonts/hanken.woff2"), {"wght": 700})
glyphs, names = font.getGlyphSet(), font.getBestCmap()


def letter(char: str, height: float, fill: str) -> str:
    """The letter as a path, its middle at 256, 256."""
    bounds = BoundsPen(glyphs)
    glyphs[names[ord(char)]].draw(bounds)
    left, bottom, right, top = bounds.bounds
    k = height / (top - bottom)
    pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    glyphs[names[ord(char)]].draw(TransformPen(pen, (k, 0, 0, -k, 256 - k * (left + right) / 2, 256 + k * (top + bottom) / 2)))
    return f'<path fill="{fill}" d="{pen.getCommands()}"/>'


def line(path: str) -> str:
    """An icon of Tabler (24 px grid) in the line of the app, 220 px large in the middle."""
    return f'<g transform="translate(146 146) scale(9.167)" fill="none" stroke="{INK}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">{path}</g>'


SIGNS = {
    "mercy": f'<circle cx="256" cy="256" r="158" fill="{INK}"/>' + letter("M", 140, GROUND),
    "girni": f'<rect x="113" y="113" width="286" height="286" rx="70" fill="none" stroke="{INK}" stroke-width="22"/>' + letter("G", 146, INK),
    "screen": line('<path d="M3 5a1 1 0 0 1 1-1h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1h-16a1 1 0 0 1-1-1zM7 20h10M9 16v4M15 16v4"/>'),
    "terminal": line('<path d="M5 7l5 5l-5 5M12 19h7"/>'),
}
for name, inside in SIGNS.items():
    file = OUT / f"{name}.svg"
    file.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-label="{name}"><title>{name}</title><rect width="512" height="512" fill="{GROUND}"/>{inside}</svg>\n')
