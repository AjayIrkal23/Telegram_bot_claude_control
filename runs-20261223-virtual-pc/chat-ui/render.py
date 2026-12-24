"""Draws the states of the bot's panel from its real view functions, in Telegram's look at phone width, light and dark.

    /home/mercy/.cache/bot-next/.venv/bin/python render.py [bot folder]

Writes <group>-<theme>.png beside this file and prints what a phone would cut, wrap or push off the screen. Nothing talks
to Telegram. The data is sample data; the texts and keyboards are the bot's own.
"""
from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOT = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/mercy/.cache/bot-next")
sys.path.insert(0, str(BOT))
os.environ.setdefault("PCS", "mercy,girni")
os.environ.setdefault("PC_NAME", "mercy")

from states import GROUPS  # noqa: E402

COLUMNS = 3


def rich(text: str) -> str:
    """The bot's HTML the way a Telegram app shows it."""
    now = time.time()

    def moment(m: re.Match) -> str:
        unix, shown = int(m[1]), m[2]
        if shown == "r":
            gap = unix - now
            size = abs(gap)
            count, unit = next(((round(size / d), u) for d, u in ((86400, "day"), (3600, "hour"), (60, "minute"), (1, "second"))
                                if size >= d), (0, "second"))
            words = f"{count} {unit}{'' if count == 1 else 's'}"
            return f'<span class="moment">{f"in {words}" if gap > 0 else f"{words} ago"}</span>'
        return f'<span class="moment">{time.strftime("%d.%m.%y, %H:%M", time.localtime(unix))}</span>'

    text = re.sub(r'<tg-time unix="(\d+)" format="(\w+)">.*?</tg-time>', moment, text)
    text = re.sub(r"(</pre>|</blockquote>)\n", r"\1", text)
    text = re.sub(r"\n(<pre>|<blockquote)", r"\1", text)
    return text.replace("<blockquote expandable>", '<blockquote class="fold">')


def keyboard(rows: list) -> str:
    out = []
    for row in rows:
        keys = []
        for b in row:
            data = b.to_dict()
            kind = "url" if "url" in data else "copy" if "copy_text" in data else ""
            style = data.get("style", "")
            keys.append(f'<div class="key {style} {kind}"><span>{html.escape(data["text"])}</span></div>')
        out.append(f'<div class="row" style="--n:{len(row)}">{"".join(keys)}</div>')
    return f'<div class="keys">{"".join(out)}</div>' if out else ""


def message(page: tuple, extra: str = "") -> str:
    text, rows = page
    return (f'<div class="message {extra}"><div class="bubble"><div class="text">{rich(text)}</div>'
            f'<div class="stamp">02:14</div></div>{keyboard(rows)}</div>')


def phone(name: str, spec: dict) -> str:
    toast = f'<div class="toast">{html.escape(spec["toast"])}</div>' if spec.get("toast") else ""
    above = "".join(message(page, "above") for page in spec.get("above", []))
    below = "".join(message(page, "note") for page in spec.get("notes", []))
    menu = ""
    if spec.get("menu"):
        menu = '<div class="menu">' + "".join(f"<div><b>/{c}</b><span>{html.escape(d)}</span></div>" for c, d in spec["menu"]) + "</div>"
    panel = message(spec["page"], "panel") if "page" in spec else ""
    return (f'<figure><figcaption>{html.escape(name)}</figcaption><div class="phone">'
            '<header><span class="chev">‹</span><span class="face">P</span><span><b>PC bot</b><small>bot</small></span></header>'
            f'<div class="chat">{toast}<div class="flow">{above}{panel}{below}</div>{menu}</div>'
            '<footer><span class="slash">≡ Menu</span><span class="field">Message</span></footer></div></figure>')


CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font: 16px/1.32 Roboto, "Noto Sans", sans-serif; padding: 20px; width: 1290px; }
body.light { --page: #dfe3e6; --ink: #101418; --chat: #a9bd9b; --bubble: #fff; --text: #000; --soft: #8a949c; --code: #2b5d86;
             --block: #eef4fa; --bar: #3390ec; --key: rgba(34, 54, 40, .34); --keytext: #fff; --head: #fff; --headtext: #000; }
body.dark { --page: #05080c; --ink: #dfe6ee; --chat: #0e1621; --bubble: #182533; --text: #f4f6f8; --soft: #6d7f8f; --code: #8fc1ee;
            --block: #20344a; --bar: #6ab3f3; --key: rgba(120, 160, 200, .17); --keytext: #fff; --head: #17212b; --headtext: #fff; }
body { background: var(--page); color: var(--ink); display: grid; grid-template-columns: repeat(3, 390px); gap: 34px 40px; }
figcaption { font-size: 14px; font-weight: 600; margin: 0 0 8px 2px; }
.phone { width: 390px; background: var(--chat); color: var(--text); border-radius: 14px; overflow: hidden; }
header { background: var(--head); color: var(--headtext); display: flex; align-items: center; gap: 12px; padding: 9px 12px; height: 56px; }
header small { display: block; font-size: 13px; color: var(--soft); }
.chev { font-size: 28px; color: var(--soft); }
.face { width: 38px; height: 38px; border-radius: 50%; background: #5b8dbe; color: #fff; display: grid; place-items: center; }
.chat { position: relative; padding: 10px 8px 8px; min-height: 120px; }
.flow { display: flex; flex-direction: column; gap: 8px; }
.message { width: fit-content; max-width: 330px; }
.bubble { background: var(--bubble); border-radius: 14px 14px 14px 5px; padding: 7px 11px 4px; position: relative; }
.text { white-space: pre-wrap; overflow-wrap: anywhere; }
.stamp { text-align: right; font-size: 12px; color: var(--soft); line-height: 1.1; }
code { font: 15px "Roboto Mono", "DejaVu Sans Mono", monospace; color: var(--code); }
pre { font: 13.5px/1.45 "Roboto Mono", "DejaVu Sans Mono", monospace; background: var(--block); border-left: 3px solid var(--bar);
      border-radius: 5px; padding: 5px 7px; margin: 5px 0 3px; white-space: pre-wrap; overflow-wrap: anywhere; }
blockquote { background: var(--block); border-left: 3px solid var(--bar); border-radius: 5px; padding: 4px 8px; margin: 5px 0 3px;
             font-size: 14.5px; position: relative; }
blockquote.fold.long { max-height: 4.2em; overflow: hidden; }
blockquote.fold.long::after { content: "⌄"; position: absolute; right: 6px; bottom: -2px; color: var(--bar); font-weight: 700; }
.moment { color: inherit; border-bottom: 1px dotted var(--soft); }
.keys { display: flex; flex-direction: column; gap: 4px; margin-top: 4px; }
.row { display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr)); gap: 4px; }
.key { background: var(--key); color: var(--keytext); border-radius: 9px; height: 42px; display: flex; align-items: center;
       justify-content: center; padding: 0 9px; position: relative; font-size: 14.5px; font-weight: 500; }
.key span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.key.primary { background: #3a8ee0; } .key.success { background: #31a24c; } .key.danger { background: #dc4a48; }
.key.url::after { content: "↗"; position: absolute; top: 2px; right: 6px; font-size: 11px; }
.key.copy::after { content: "⧉"; position: absolute; top: 2px; right: 6px; font-size: 12px; }
.toast { position: absolute; z-index: 2; left: 50%; top: 10px; transform: translateX(-50%); background: rgba(20, 24, 30, .9); color: #fff;
         border-radius: 20px; padding: 8px 16px; font-size: 14px; white-space: nowrap; }
.menu { margin-top: 10px; background: var(--bubble); border-radius: 12px; padding: 4px 14px; }
.menu div { display: flex; gap: 12px; padding: 9px 0; } .menu b { width: 96px; color: var(--bar); } .menu span { color: var(--soft); }
footer { background: var(--head); display: flex; gap: 10px; align-items: center; padding: 8px 10px; height: 50px; }
.slash { background: #3a8ee0; color: #fff; border-radius: 16px; padding: 5px 11px; font-size: 14px; font-weight: 600; }
.field { color: var(--soft); }
.cut { outline: 3px solid #ff00aa; }
"""

# widths: a keyboard may widen its bubble, as in the apps; then mark what is cut, what wraps in monospace, what is too tall
JS = """
const report = {cut: [], wrapped: [], tall: []};
for (const q of document.querySelectorAll('blockquote.fold')) if (q.scrollHeight > 4.4 * 15 * 1.32) q.classList.add('long');
for (const m of document.querySelectorAll('.message')) {
  const keys = m.querySelector('.keys'); let need = 0;
  if (keys) for (const row of keys.children) {
    const spans = [...row.querySelectorAll('span')];
    const widest = Math.max(...spans.map(s => s.scrollWidth));
    need = Math.max(need, spans.length * (widest + 20) + (spans.length - 1) * 4);
  }
  const width = Math.min(330, Math.max(m.getBoundingClientRect().width, need));
  m.style.width = width + 'px';
}
for (const f of document.querySelectorAll('figure')) {
  const name = f.querySelector('figcaption').textContent;
  for (const s of f.querySelectorAll('.key span')) if (s.scrollWidth > s.clientWidth + 1) {
    s.parentElement.classList.add('cut'); report.cut.push(name + ': ' + s.textContent);
  }
  for (const p of f.querySelectorAll('.panel pre')) {
    const probe = document.createElement('span'); probe.style.whiteSpace = 'pre'; probe.textContent = p.textContent; p.appendChild(probe);
    if (probe.getBoundingClientRect().width > p.clientWidth) report.wrapped.push(name);
    probe.remove();
  }
  const panel = f.querySelector('.message.panel');
  if (panel && panel.getBoundingClientRect().height > 640) report.tall.push(name + ': ' + Math.round(panel.getBoundingClientRect().height) + 'px');
}
document.body.dataset.report = encodeURIComponent(JSON.stringify(report));
document.body.dataset.height = document.documentElement.scrollHeight;
"""


def chrome(*args: str) -> str:
    base = ["google-chrome", "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
            f"--user-data-dir={tempfile.mkdtemp()}", "--no-first-run"]
    return subprocess.run([*base, *args], capture_output=True, text=True, timeout=90).stdout


def main() -> None:
    found = {"cut": set(), "wrapped": set(), "tall": set()}
    with tempfile.TemporaryDirectory() as work:
        for group, states in GROUPS.items():
            frames = "".join(phone(name, spec) for name, spec in states)
            for theme in ("light", "dark"):
                page = Path(work) / f"{group}-{theme}.html"
                page.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}</style><body class="{theme}">{frames}'
                                f"<script>{JS}</script></body>")
                dom = chrome("--window-size=1330,900", "--virtual-time-budget=2000", "--dump-dom", page.as_uri())
                height = int(re.search(r'data-height="(\d+)"', dom)[1])
                report = json.loads(__import__("urllib.parse").parse.unquote(re.search(r'data-report="([^"]*)"', dom)[1]))
                for kind, items in report.items():
                    found[kind].update(items)
                chrome(f"--window-size=1330,{height}", "--virtual-time-budget=2000", f"--screenshot={HERE / f'{group}-{theme}.png'}",
                       page.as_uri())
                print(f"{group}-{theme}.png 1330x{height}")
    for kind, items in found.items():
        print(f"{kind}: {sorted(items) or 'none'}")


if __name__ == "__main__":
    main()
