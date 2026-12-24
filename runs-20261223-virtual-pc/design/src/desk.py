"""Draws the three made-up desktops that stand in the live view: python3 -B desk.py   Never a picture of his real screen (contracts 20.1)."""
from __future__ import annotations

import html
import re
import subprocess
from pathlib import Path

from data import wave
from kit import icon
from logo_sheet import shoot

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
CODE = Path("/home/mercy/.cache/bot-next/vpc/web/src/core/lib/color.ts").read_text()
DOCK = [("folder", "#E8652B"), ("world", "#3C7DD9"), ("code", "#2B7BC4"), ("terminal-2", "#3B2E3E"), ("mail", "#3F9FD6"), ("photo", "#7A53C4"), ("settings", "#6C7079")]
TREE = ["src", "  core", "    kit", "    lib", "      bytes.ts", "*     color.ts", "      crypto.ts", "      format.ts", "      pin.ts", "    net", "    pages", "    shell", "    state", "  styles", "public", "scripts", "package.json", "vite.config.ts"]
TERM = """<b>mercy@mercy</b>:<i>~/CODE_FILES/assist/web</i>$ npm run build

> vpc-web@1.0.0 build
> tsc --noEmit && vite build

vite v8.4.5 building for production...
<em>✓</em> 412 modules transformed.
dist/index.html                  1.12 kB
dist/assets/main-WY-u4wf8.css   41.60 kB
dist/assets/main-CBjMz9RS.js   318.44 kB
<em>✓ built in 1.84s</em>
<b>mercy@mercy</b>:<i>~/CODE_FILES/assist/web</i>$ <u> </u>"""


def paint(code: str) -> str:
    text = html.escape(code, quote=False)
    text = re.sub(r"(/\*\*.*?\*/)", r"<q>\1</q>", text)
    text = re.sub(r"\b(const|function|return|export|for|if|let)\b(?![^<]*</q>)", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w#])(\d+(?:\.\d+)?)(?![^<]*</q>)", r"<i>\1</i>", text)
    text = re.sub(r"\b(string|number)\b(?![^<]*</q>)", r"<em>\1</em>", text)
    return "".join(f"<li>{line or ' '}</li>" for line in text.split("\n"))


def window(title: str, body: str, box: str, cls: str = "") -> str:
    return (f'<section class="win {cls}" style="{box}"><header><span>{title}</span><nav>{icon("minus", 18)}{icon("square", 14)}{icon("x", 18)}</nav></header>{body}</section>')


def shell(inside: str, dock: bool, wall: str) -> str:
    bar = '<div class="bar"><b>Activities</b><b>23 Dec  14:32</b><span>' + "".join(icon(n, 20) for n in ("wifi", "volume", "battery-3")) + "</span></div>"
    apps = "".join(f'<i style="background:{c}">{icon(n, 34)}</i>' for n, c in DOCK)
    return f'{bar if dock else ""}<div class="wall {wall}"></div>{f"<div class=dock>{apps}</div>" if dock else ""}{inside}'


def bars() -> str:
    counts = [42, 38, 55, 71, 128, 340, 512, 488, 301, 260, 244, 390, 466, 402, 188]
    return "".join(f'<li style="--h:{v / 5.4:.0f}%"><b>{v}</b><i></i><span>{i:02d}</span></li>' for i, v in enumerate(counts))


def scenes() -> dict[str, str]:
    code = window("color.ts, assist", f'<div class="ide"><ol class="tree">{"".join(f"<li class={chr(34)}{"on" if t[0] == "*" else ""}{chr(34)}>{t.lstrip("*").replace(" ", "&ensp;")}</li>" for t in TREE)}</ol>'
                  f'<div><p class="tabs"><b>color.ts</b><span>theme.ts</span><span>PcBadge.tsx</span></p><ol class="code">{paint(CODE)}</ol></div></div>', "left:104px;top:52px;width:1290px;height:976px", "dark")
    term = window("build: ~/CODE_FILES/assist/web", f'<pre class="term">{TERM}</pre>', "left:1020px;top:560px;width:868px;height:488px", "dark")
    page = window("Gate counts, Office", f'<div class="site"><aside><b>Gate counts</b><span class="on">Today</span><span>Week</span><span>Cameras</span><span>Reports</span></aside><main><h1>Gate 5, today</h1>'
                  f'<div class="nums"><p><small>In</small>3,925</p><p><small>Out</small>3,611</p><p><small>Inside now</small>314</p></div><ul class="bars">{bars()}</ul></main></div>', "left:60px;top:40px;width:1800px;height:990px", "light")
    line = " ".join(f"{i * 14.4:.0f},{180 - v * 3:.0f}" for i, v in enumerate(wave(26, 9, 1.1, {20: 18}, 100)))
    mon = window("Monitor", f'<div class="mon"><svg viewBox="0 0 1426 200"><polyline points="{line}" fill="none" stroke="#7fd8a4" stroke-width="3"/></svg>'
                 f'<table>{"".join(f"<tr><td>{n}</td><td>{u}</td><td>{c}</td><td>{m}</td></tr>" for n, u, c, m in (("Name", "User", "CPU", "Memory"), ("chrome", "mercy", "8.1 %", "2.9 GB"), ("claude", "mercy", "3.0 %", "1.4 GB"), ("code", "mercy", "2.2 %", "1.8 GB"), ("gnome-shell", "mercy", "1.4 %", "0.6 GB"), ("node", "mercy", "1.1 %", "0.9 GB"), ("pipewire", "mercy", "0.6 %", "0.1 GB"), ("dockerd", "root", "0.4 %", "0.3 GB")))}</table></div>', "left:180px;top:90px;width:1500px;height:880px", "dark")
    return {"tcl": shell(page, False, "b"), "samsung": shell(code + term, True, "a"), "lg": shell(mon, False, "c")}


CSS = (HERE / "desk.css").read_text()

if __name__ == "__main__":
    ASSETS.mkdir(exist_ok=True)
    for name, body in scenes().items():
        source = ASSETS / f"desk-{name}.html"
        source.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}</style><body>{body}')
        shoot(source, ASSETS / f"desk-{name}.png", 1920, 1080)
        subprocess.run(["magick", ASSETS / f"desk-{name}.png", "-quality", "88", ASSETS / f"desk-{name}.webp"], check=True)
        (ASSETS / f"desk-{name}.png").unlink()
        source.unlink()
