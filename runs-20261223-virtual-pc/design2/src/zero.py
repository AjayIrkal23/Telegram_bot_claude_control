"""His wish: a zero without a slash, but for terminal and code. Cuts Iosevka's plain zero into a file of its own:
python3 zero.py <iosevka 400.woff2> <500.woff2> <700.woff2>   Writes ../assets/fonts/iosevka-zero-<weight>.woff2 (fontsource package `iosevka`, OFL 1.1)"""
import sys
from pathlib import Path

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont

OUT = Path(__file__).resolve().parent.parent / "assets/fonts"
for weight, source in zip((400, 500, 700), sys.argv[1:4]):
    font = TTFont(source)
    for table in font["cmap"].tables:
        if table.isUnicode() and 0x30 in table.cmap:
            table.cmap[0x30] = "zero.cv76-1"
    options = Options(flavor="woff2", layout_features=[], notdef_outline=True)
    cut = Subsetter(options)
    cut.populate(unicodes=[0x30])
    cut.subset(font)
    font.flavor = "woff2"
    font.save(OUT / f"iosevka-zero-{weight}.woff2")
