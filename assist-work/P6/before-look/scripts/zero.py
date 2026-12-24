"""Makes src/styles/fonts/zero.woff2: the zero of Atkinson Hyperlegible Next without its slash, in every weight, and nothing else.

The font has only the zero with a slash and no feature that takes it out. The slash cuts the inside of the figure into two halves; their outer
arcs are the outline of the figure made smaller. So the inside is drawn again as that smaller outline, once for each master of the font.
Run it again only when the font package changes:  python3 scripts/zero.py   (needs fonttools and brotli; the build does not run it)
"""
from pathlib import Path

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.ttLib.tables.TupleVariation import TupleVariation

web = Path(__file__).resolve().parent.parent
source = web / "node_modules/@fontsource-variable/atkinson-hyperlegible-next/files/atkinson-hyperlegible-next-latin-wght-normal.woff2"
target = web / "src/styles/fonts/zero.woff2"

font = TTFont(source)
keep = Options(layout_features=["tnum", "pnum"], flavor="woff2", hinting=False, name_IDs=[0, 1, 2, 13, 14], notdef_outline=True)
cut = Subsetter(keep)
cut.populate(unicodes=[0x30])
cut.subset(font)

glyph = font["glyf"]["zero"]
points = list(glyph.coordinates)
OUTER = glyph.endPtsOfContours[0] + 1
assert glyph.numberOfContours == 3, "the zero is drawn in another way now: look at it before you go on"


def inside(master):
    """The outline of the figure, as small as its inside is in this master, and the other way round, so that it is a hole."""
    def side(part, axis):
        values = [p[axis] for p in part]
        return min(values), max(values)
    outer, inner = master[:OUTER], master[OUTER:len(points)]
    ends = [(side(outer, axis), side(inner, axis)) for axis in (0, 1)]
    small = [tuple(b0 + (p[axis] - a0) * (b1 - b0) / (a1 - a0) for axis, ((a0, a1), (b0, b1)) in enumerate(ends)) for p in outer]
    return small[:1] + small[:0:-1]


base = inside(points)
changes = []
for variation in font["gvar"].variations["zero"]:
    # Every master stands alone in this font: at its peak no other one adds anything.
    delta = [d or (0, 0) for d in variation.coordinates]
    assert None not in variation.coordinates, "deltas that have to be guessed first"
    master = [(x + dx, y + dy) for (x, y), (dx, dy) in zip(points, delta)]
    moved = [(round(nx - x), round(ny - y)) for (nx, ny), (x, y) in zip(inside(master), base)]
    changes.append(TupleVariation(variation.axes, delta[:OUTER] + moved + delta[len(points):]))

flags = list(glyph.flags[:OUTER])
glyph.coordinates = GlyphCoordinates([(round(x), round(y)) for x, y in points[:OUTER] + base])
glyph.flags = type(glyph.flags)(flags + flags[:1] + flags[:0:-1])
glyph.endPtsOfContours = [OUTER - 1, 2 * OUTER - 1]
glyph.numberOfContours = 2
font["gvar"].variations["zero"] = changes
for record in font["name"].names:
    if record.nameID == 1:
        record.string = "Assist Zero"
target.parent.mkdir(exist_ok=True)
font.save(target)
print(f"{target.relative_to(web)}: {target.stat().st_size} bytes")
