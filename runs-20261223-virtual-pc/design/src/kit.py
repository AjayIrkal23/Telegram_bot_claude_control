"""The parts that every page is made of. The pages are written out as finished HTML, so that a double click opens them."""
from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from marks import switch

TABLER = Path("/home/mercy/.cache/bot-next/vpc/web/node_modules/@tabler/icons/icons")
PCS = {
    "mercy": {"letter": "M", "shape": "circle", "place": "Home desktop",
              "line": {"fill": "#5B4BD6", "on-fill": "#FFFFFF", "light": "#5141C4", "rail": "#5141C4", "dark": "#A99BFF"}},
    "girni": {"letter": "G", "shape": "square", "place": "Office server, shared",
              "line": {"fill": "#F29A1F", "on-fill": "#1F1400", "light": "#9A5300", "rail": "#B36200", "dark": "#FFB454"}},
}
TABS = [("overview", "Overview", "gauge"), ("screen", "Screen", "device-desktop"), ("terminal", "Terminal", "terminal-2"),
        ("files", "Files", "folder"), ("settings", "Settings", "adjustments")]


@cache
def _drawing(name: str, filled: bool) -> str:
    text = (TABLER / ("filled" if filled else "outline") / f"{name}.svg").read_text()
    return re.sub(r"\s*\n\s*", "", re.sub(r"<!--.*?-->|<svg[^>]*>|</svg>", "", text, flags=re.S))


def icon(name: str, size: int = 22, filled: bool = False, stroke: float = 1.9, cls: str = "") -> str:
    paint = 'fill="currentColor"' if filled else f'fill="none" stroke="currentColor" stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round"'
    return f'<svg{f" class={cls}" if cls else ""} viewBox="0 0 24 24" width="{size}" height="{size}" {paint} aria-hidden="true">{_drawing(name, filled)}</svg>'


def scope(pc: str) -> str:
    """What `<PcScope>` puts on its element: the colours, and new, the shape."""
    line = "".join(f"--pc-{k}:{v};" for k, v in PCS[pc]["line"].items())
    return f'data-pc="{pc}" data-shape="{PCS[pc]["shape"]}" style="{line}"'


def mark(pc: str, size: int = 40, painted: bool = False) -> str:
    """painted: on the head in the colour of the PC the mark turns its colours round."""
    return f'<span class="mark" {scope(pc)} data-painted="{str(painted).lower()}" aria-hidden="true"><i style="--size:{size}px">{PCS[pc]["letter"]}</i></span>'


def logo(size: int = 28) -> str:
    return f'<svg class="logo" viewBox="0 0 96 96" width="{size}" height="{size}" aria-hidden="true">{switch("currentColor")}</svg>'


def button(label: str, sign: str = "", kind: str = "", attrs: str = "", size: int = 22) -> str:
    return f'<button type="button" class="button"{f" data-kind={kind}" if kind else ""} {attrs}>{icon(sign, size) if sign else ""}<span>{label}</span></button>'


def round_button(sign: str, label: str, attrs: str = "", size: int = 24, cls: str = "round") -> str:
    return f'<button type="button" class="{cls}" aria-label="{label}" {attrs}>{icon(sign, size)}</button>'


def lamps(value: float, label: str) -> str:
    return f'<span class="lamps" role="meter" aria-label="{label}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{value:g}" style="--v:{value:g}"></span>'


def curve(values: list[float], top: float, height: int = 40, second: list[float] | None = None, label: str = "", end: bool = True, limit: str = "") -> str:
    """60 seconds: a 2 px line, a wash of the same colour below it, a round or square end. The second line is thinner and dashed.
    `limit` names the value at the upper edge, which then gets a hairline."""
    def points(row: list[float]) -> list[tuple[float, float]]:
        return [(i * 100 / (len(row) - 1), height - 2 - min(v, top) / top * (height - 5)) for i, v in enumerate(row)]
    def path(row: list[float]) -> str:
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points(row))
    line = path(values)
    more = f'<path class="second" d="{path(second)}"/>' if second else ""
    last = points(values)[-1][1]
    dot = f'<i class="end" style="top:{last / height * 100:.1f}%"></i>' if end else ""
    edge = f'<small>{limit}</small>' if limit else ""
    return (f'<span class="curve" role="img" aria-label="{label}" style="--high:{height}px">{edge}<svg viewBox="0 0 100 {height}" preserveAspectRatio="none">'
            f'<path class="wash" d="{line}L100 {height}L0 {height}Z"/>{more}<path class="first" d="{line}"/></svg>{dot}</span>')


def lock_chip(left: str = "27 min") -> str:
    if not left:
        return f'<button type="button" class="chip">{icon("lock", 18)}<span>Unlock</span></button>'
    return f'<button type="button" class="chip" aria-label="Unlocked for {left}. Lock now">{icon("lock-open", 18)}<span>{left}</span></button>'


def head(pc: str, title: str, note: str, right: str = "", back: bool = False) -> str:
    """The painted head of every page of a PC: which PC, where in it, how long it stays open, and the way to the other one."""
    first = round_button("chevron-left", "Back", cls="onhead back") if back else ""
    return f'<header class="head">{first}{mark(pc, 40, True)}<div class="names"><h1>{title}</h1><p>{note}</p></div>{right}</header>'


def other(pc: str) -> str:
    to = "girni" if pc == "mercy" else "mercy"
    return f'<button type="button" class="other" aria-label="Switch to {to}">{mark(to, 36)}</button>'


def tabbar(pc: str, here: str) -> str:
    items = "".join(f'<button type="button"{" aria-current=page" if key == here else ""}><i>{icon(sign, 24, filled=key == here and key != "settings" and (TABLER / "filled" / f"{sign}.svg").exists(), stroke=2.2 if key == here else 1.8)}</i>{title}</button>'
                    for key, title, sign in TABS)
    return f'<div class="dock" {scope(pc)}><nav class="tabs" aria-label="Parts of {pc}">{items}</nav>{round_button("search", "Search")}</div>'


def sidebar(pc: str = "", here: str = "") -> str:
    lines = ""
    for name in PCS:
        stops = "".join(f'<li><button type="button"{" aria-current=page" if name == pc and key == here else ""}>{icon(sign, 20)}{title}</button></li>' for key, title, sign in TABS)
        lines += f'<section class="line" {scope(name)}><h2>{mark(name, 30)}{name}<small>{"182 ms" if name == "mercy" else "171 ms"}</small></h2><ul>{stops}</ul></section>'
    foot = "".join(f'<button type="button">{icon(sign, 20)}{title}</button>' for sign, title in
                   (("activity", "Activity"), ("devices", "Paired devices"), ("settings", "This app"), ("lock", "Lock everything")))
    current = "" if pc else " aria-current=page"
    return (f'<aside class="sidebar"><p class="brand">{logo(30)}<span>Docketrun<br>Assist</span></p>'
            f'<button type="button" class="find">{icon("search", 20)}Search<kbd>Ctrl K</kbd></button>'
            f'<button type="button" class="all"{current}>{icon("layout-grid", 20)}Your PCs</button>{lines}<div class="foot">{foot}</div></aside>')


def system_bar() -> str:
    """The phone's own bar, drawn for the pictures only. In the app this room is `--safe-top`."""
    return (f'<div class="system" aria-hidden="true"><span>14:32</span><span>{icon("antenna-bars-5", 18, stroke=2.4)}{icon("wifi", 18, stroke=2.2)}'
            f'{icon("battery-3", 22)}</span></div>')


THEME = ("(()=>{const q=new URLSearchParams(location.search),r=document.documentElement;"
         "r.dataset.theme=q.get('theme')??(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')})()")


def page(title: str, body: str, css: str, cls: str = "") -> str:
    rail = "(min-width: 600px)" if "data-rail" in body else "(min-width: 600px) and (max-width: 959px)"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title}</title>
<link rel="icon" href="../logo/1-switch/favicon.svg">
<link rel="stylesheet" href="../tokens.css">
<link rel="stylesheet" href="css/base.css">
<link rel="stylesheet" href="css/shell.css">
<link rel="stylesheet" href="css/rail.css" media="{rail}">
<link rel="stylesheet" href="css/{css}.css">
<script>{THEME}</script>
</head>
<body class="page-{cls or css}">
{body}
</body>
</html>
"""
