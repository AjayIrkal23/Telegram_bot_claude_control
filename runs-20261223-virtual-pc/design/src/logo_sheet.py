"""Draws design/logos.png, the sheet on which he chooses: python3 logo_sheet.py   (after logos.py; one Chrome run)."""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

from logos import FONT, OUT
from marks import MARKS

HERE = Path(__file__).resolve().parent
DESIGN = HERE.parent
WORDMARK = Path.home() / "CODE_FILES/site-sync-vista/.claude/runs/20261019T2045-files-knowledge-v2/probe/logo-docketrun.png"
TABLER = Path("/home/mercy/.cache/bot-next/vpc/web/node_modules/@tabler/icons/icons")
IDEAS = {
    "1-switch": "A square and a circle make a D. The hole is a switch, and it is on.",
    "2-eye": "The O of your company logo. Its pupil is now a mouse pointer.",
    "3-steps": "The pixels of your company logo climb on and build an A.",
}
NEIGHBOURS = [("phone", "Phone", "#1E9E57"), ("message-circle", "Messages", "#0A84FF"), None, ("camera", "Camera", "#3A3D44"),
              ("map-pin", "Maps", "#E8453C"), ("photo", "Photos", "#8A4FD0")]


def tabler(name: str, px: int) -> str:
    text = (TABLER / "filled" / f"{name}.svg").read_text()
    return re.sub(r"<svg[^>]*>", f'<svg viewBox="0 0 24 24" width="{px}" height="{px}" fill="currentColor">', re.sub(r"<!--.*?-->", "", text, flags=re.S), count=1)


def inline(key: str, name: str, extra: str = "") -> str:
    """The file itself. Ids are made its own, because the same mask stands several times on the page."""
    text = (OUT / key / f"{name}.svg").read_text()
    inline.count += 1
    text = re.sub(r"(eye-\w+-\w+)", rf"\1-{inline.count}", text)
    return text.replace("<svg ", f"<svg {extra} ", 1)


inline.count = 0


def home(key: str) -> str:
    cells = ""
    for spot in NEIGHBOURS:
        if spot is None:
            cells += f'<div>{inline(key, "icon", "class=app")}<span>Assist</span></div>'
        else:
            icon, label, colour = spot
            cells += f'<div><i class="app" style="background:{colour}">{tabler(icon, 56)}</i><span>{label}</span></div>'
    return f'<div class="home">{cells}</div>'


def column(key: str, number: int) -> str:
    _, name = MARKS[key]
    return f"""<section class="{'pick' if number == 1 else ''}">
<div class="big">{inline(key, 'icon')}</div>
<h2><b>{number}</b>{name}</h2><p class="idea">{IDEAS[key]}</p>
<div class="plate">{inline(key, 'name')}</div><div class="plate dark">{inline(key, 'name-dark')}</div>
<div class="plate one">{inline(key, 'name-one-colour')}</div>
{home(key)}
<div class="tab">{inline(key, 'favicon')}<span>Docketrun Assist</span></div>
<div class="chat"><i>{inline(key, 'icon-full')}</i><span><b>Assist</b><small>bot</small></span></div>
<div class="note"><div class="bar"><span>9:41</span>{inline(key, 'badge')}</div>
<div class="card"><i>{inline(key, 'badge')}</i><span><b>mercy</b><small>Build has ended.</small></span></div></div>
</section>"""


CSS = """
@font-face{font-family:A;src:url(file://FONT);font-weight:200 800}
*{box-sizing:border-box;margin:0}body{width:1200px;padding:44px 24px 40px;background:#fff;color:#0B1A3F;font:400 32px/1.25 A}
header{padding:0 18px 34px}h1{font-size:60px;font-weight:800;letter-spacing:-.025em;line-height:1.05}
.from{position:relative;margin-top:34px;width:1116px;height:196px}.from img{width:1116px;display:block}
.from u{position:absolute;top:0;height:178px;background:rgb(255 255 255/.8)}
.from b{position:absolute;top:auto;bottom:-26px;width:46px;height:46px;border-radius:50%;background:#0B1A3F;color:#fff;display:grid;place-items:center;font-size:30px;font-weight:700;transform:translateX(-50%)}
main{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:22px}
section{padding:28px 16px 18px;border-radius:44px;display:grid;gap:16px;align-content:start}.pick{background:#E6ECFA}
.big svg{display:block;width:290px;height:290px;margin:0 auto}
h2{display:flex;align-items:center;justify-content:center;gap:14px;font-size:44px;font-weight:800;letter-spacing:-.02em;margin-top:8px}
h2 b{width:46px;height:46px;border-radius:50%;background:#0B1A3F;color:#fff;display:grid;place-items:center;font-size:30px;letter-spacing:0;font-weight:700}
.idea{text-align:center;height:134px;padding:0 4px;text-wrap:balance}
.plate{height:128px;border-radius:22px;background:#fff;display:grid;place-items:center;border:2px solid #D8DFEE}.plate svg{height:84px;display:block}
.plate.dark{background:#0B1A3F;border-color:#0B1A3F}.plate.one svg{height:62px}.plate.one{height:96px}
.home{display:grid;grid-template-columns:repeat(3,1fr);gap:22px 0;padding:28px 8px 22px;border-radius:30px;background:linear-gradient(160deg,#7E9CC7,#45608E 55%,#8C7D92);color:#fff;text-align:center;font-size:22px;font-weight:600}
.app{display:grid;place-items:center;width:92px;height:92px;margin:0 auto 6px;border-radius:21px;font-style:normal}
.tab{display:flex;align-items:center;gap:14px;height:78px;padding:0 20px;border-radius:20px 20px 0 0;background:#fff;border:2px solid #D8DFEE;border-bottom:0;font-size:28px;white-space:nowrap}.tab svg{width:44px;height:44px;flex:none}
.chat{display:flex;align-items:center;gap:18px;padding:14px 18px;border-radius:22px;background:#17212B;color:#fff}
.chat i{width:92px;height:92px;border-radius:50%;overflow:hidden;flex:none}.chat svg{width:92px;height:92px;display:block}
.chat b,.note b{display:block;font-size:32px;font-weight:700;line-height:1.15}small{font-size:27px;opacity:.72}
.note{border-radius:22px;background:#20242C;color:#fff;overflow:hidden;padding-bottom:12px}
.bar{display:flex;align-items:center;gap:12px;height:54px;padding:0 18px;font-size:26px;font-weight:600}.bar svg{width:32px;height:32px}
.card{display:flex;align-items:center;gap:16px;margin:0 12px;padding:14px;border-radius:24px;background:#333A46}
.card i{width:64px;height:64px;border-radius:50%;background:#2E50A0;display:grid;place-items:center;flex:none}.card svg{width:38px;height:38px}
footer{margin:20px 0 0;padding:28px 34px;border-radius:36px;background:#0B1A3F;color:#fff;font-size:38px;line-height:1.25}footer b{font-weight:800}
"""


def page() -> str:
    veil = "".join(f'<u style="left:{a}px;width:{b - a}px"></u>' for a, b in ((284, 1059),))
    veil += '<u style="left:1059px;width:18px;top:49px;height:129px"></u>'
    spots = "".join(f'<b style="left:{x}px">{n}</b>' for n, x in ((1, 91), (2, 217), (3, 1077)))
    columns = "".join(column(key, i + 1) for i, key in enumerate(MARKS))
    return (f'<!doctype html><meta charset="utf-8"><style>{CSS.replace("FONT", str(FONT))}</style><header><h1>Docketrun Assist: which logo?</h1>'
            f'<div class="from"><img src="file://{WORDMARK}" alt="">{veil}{spots}</div></header><main>{columns}</main>'
            "<footer><b>My pick is 1.</b> It is clear at every size, and it is the app itself: mercy’s circle and girni’s square in one letter.</footer>")


def shoot(source: Path, target: Path, width: int, height: int, scale: float = 1) -> None:
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                        f"--user-data-dir={profile}", f"--window-size={width},{height}", f"--force-device-scale-factor={scale}",
                        "--virtual-time-budget=2000", f"--screenshot={target}", f"file://{source}"], check=True, capture_output=True, timeout=90)


if __name__ == "__main__":
    height = int(sys.argv[1]) if len(sys.argv) > 1 else 2322
    source = DESIGN / "logo" / "sheet.html"
    source.write_text(page())
    shoot(source, DESIGN / "logos.png", 1200, height)
