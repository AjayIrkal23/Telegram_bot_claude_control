"""Draws a page of the chat as Telegram draws it, at phone widths of 360 and 412 px and on the desktop, light and dark, and a
notification as Android, an iPhone and Windows show it. The beginning is $N/chat-ui/render.py."""
from __future__ import annotations

import html
import json
import re
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WIDTHS = (("360", 360), ("412", 412), ("desktop", 600))


MOMENT = re.compile(r'<tg-time unix="(\d+)" format="(\w+)">.*?</tg-time>')


def _moment(found: re.Match) -> str:
    """A time as the app writes it: "r" says how long ago, the others give a date. That one is always the same here, and what is still to
    come in steps of five minutes: a picture that is another one at each run would be looked at anew each time."""
    if found[2] != "r":
        return "25.12.26, 09:12"
    away = time.time() - int(found[1])
    if away < 0:
        return f"in {-(away // 300) * 5:.0f} minutes"
    size, unit = next(((s, u) for least, s, u in ((86400, 86400, "day"), (3600, 3600, "hour"), (90, 60, "minute")) if away >= least), (1, ""))
    count = round(away / size)
    return f"{count} {unit}{'' if count == 1 else 's'} ago" if unit else "just now"


def read(text: str) -> str:
    """What can be read of a message, as it stands on the picture."""
    return html.unescape(re.sub(r"<[^>]+>", "", MOMENT.sub(_moment, text)))


def rich(text: str) -> str:
    """The bot's HTML the way a Telegram app shows it."""
    text = MOMENT.sub(lambda m: f'<span class="moment">{_moment(m)}</span>', text)
    text = re.sub(r"(</pre>|</blockquote>)\n", r"\1", text)
    text = re.sub(r"\n(<pre>|<blockquote)", r"\1", text)
    return text.replace("<blockquote expandable>", '<blockquote class="fold">')


def keyboard(rows: list) -> str:
    out = []
    for row in rows:
        keys = [f'<div class="key {b.get("style", "")} {"opens" if b.get("opens") else ""}"><span>{html.escape(b["text"])}</span></div>' for b in row]
        out.append(f'<div class="row" style="--n:{len(row)}">{"".join(keys)}</div>')
    return f'<div class="keys">{"".join(out)}</div>' if out else ""


def phone(page: dict, width: str, pixels: int, theme: str) -> str:
    bubbles = "".join(f'<div class="message"><div class="bubble">{rich(m["text"])}</div>{keyboard(m["rows"])}</div>' for m in page["messages"])
    toast = f'<div class="toast">{html.escape(page["popup"])}</div>' if page.get("popup") else ""
    toast += "".join(f'<div class="toast beneath">{html.escape(text)}</div>' for text in page.get("popups", ()))
    return (f'<div class="phone {theme} w{width}" style="width:{pixels}px" data-width="{width} {theme}">'
            '<header><span>‹</span><span class="face">D</span><b>Docketrun Assist<small>bot</small></b></header>'
            f'<div class="chat">{toast}{bubbles}</div><footer><span class="menu">≡ Assist</span><span>Message</span></footer></div>')


def cards(note: dict, pc: str, theme: str) -> str:
    """The notification of one push: its title is the PC (public/sw.js), its body the text."""
    body = html.escape(note["text"])
    shapes = (("Android", f'<div class="android"><small>Docketrun Assist · now</small><b>{pc}</b><p>{body}</p></div>'),
              ("iPhone", f'<div class="iphone"><i>D</i><div><b>{pc}</b><p>{body}</p></div><small>now</small></div>'),
              ("Windows", f'<div class="windows"><small>Docketrun Assist</small><b>{pc}</b><p>{body}</p></div>'))
    return "".join(f'<figure class="{theme}" data-width="{name} {theme}"><figcaption>{name}</figcaption>{card}</figure>' for name, card in shapes)


CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font: 16px/1.32 Roboto, "Noto Sans", "Noto Sans Symbols2", sans-serif; padding: 8px; width: 1420px; background: #777; display: grid; gap: 8px;
       grid-template-columns: 360px 412px 600px; align-items: start; }
.light { --chat: #a9bd9b; --bubble: #fff; --text: #000; --soft: #707a83; --code: #2b5d86; --block: #eef4fa; --bar: #3390ec;
         --key: rgba(34, 54, 40, .55); --keytext: #fff; --head: #fff; --card: #fff; }
.dark { --chat: #0e1621; --bubble: #182533; --text: #f4f6f8; --soft: #8797a5; --code: #8fc1ee; --block: #20344a; --bar: #6ab3f3;
        --key: rgba(120, 160, 200, .24); --keytext: #fff; --head: #17212b; --card: #22272e; }
.phone { background: var(--chat); color: var(--text); border-radius: 12px; overflow: hidden; }
header, footer { background: var(--head); display: flex; align-items: center; gap: 10px; padding: 8px 12px; }
header small { display: block; font-size: 13px; color: var(--soft); font-weight: 400; }
.face { width: 36px; height: 36px; border-radius: 50%; background: #2e50a0; color: #fff; display: grid; place-items: center; }
.menu { background: #3a8ee0; color: #fff; border-radius: 16px; padding: 4px 10px; font-size: 14px; }
footer span + span { color: var(--soft); }
.chat { position: relative; padding: 10px 8px; display: flex; flex-direction: column; gap: 8px; }
.message { width: fit-content; max-width: 330px; }
.w412 .message { max-width: 380px; } .wdesktop .message { max-width: 430px; }
.bubble { background: var(--bubble); border-radius: 14px 14px 14px 5px; padding: 7px 11px; white-space: pre-wrap; overflow-wrap: anywhere; }
code { font: 15px "Roboto Mono", "DejaVu Sans Mono", monospace; color: var(--code); }
pre { font: 13.5px/1.45 "Roboto Mono", "DejaVu Sans Mono", monospace; background: var(--block); border-left: 3px solid var(--bar);
      border-radius: 5px; padding: 5px 7px; margin: 5px 0 3px; white-space: pre-wrap; overflow-wrap: anywhere; }
blockquote { background: var(--block); border-left: 3px solid var(--bar); border-radius: 5px; padding: 4px 8px; margin: 5px 0 3px; font-size: 14.5px; }
blockquote.fold { max-height: 4.2em; overflow: hidden; }
.moment { border-bottom: 1px dotted var(--soft); }
.keys { display: flex; flex-direction: column; gap: 4px; margin-top: 4px; }
.row { display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr)); gap: 4px; }
.key { background: var(--key); color: var(--keytext); border-radius: 9px; height: 42px; display: flex; align-items: center;
       justify-content: center; padding: 0 9px; position: relative; font-size: 14.5px; font-weight: 500; }
.wdesktop .key { height: 36px; }
.key span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.key.primary { background: #3a8ee0; } .key.success { background: #2c8f45; } .key.danger { background: #c9403e; }
.key.opens::after { content: "↗"; position: absolute; top: 2px; right: 6px; font-size: 11px; }
.cut { outline: 3px solid #ff00aa; }
.toast { position: absolute; z-index: 2; left: 12px; right: 12px; top: 40%; background: rgba(20, 24, 30, .94); color: #fff; border-radius: 12px;
         padding: 12px 16px; font-size: 15px; text-align: center; }
.toast.beneath { position: static; }
figure { background: var(--chat); color: var(--text); border-radius: 12px; padding: 12px; }
figcaption { font-size: 13px; color: var(--soft); margin-bottom: 8px; }
.android, .windows { background: var(--card); border-radius: 18px; padding: 12px 16px; max-width: 380px; }
.windows { border-radius: 6px; border: 1px solid #888; }
.iphone { background: var(--card); border-radius: 22px; padding: 12px; display: flex; gap: 10px; max-width: 380px; }
.iphone i { flex: none; width: 36px; height: 36px; border-radius: 8px; background: #2e50a0; color: #fff; display: grid; place-items: center; }
.iphone div { flex: 1; }
figure small { font-size: 12px; color: var(--soft); display: block; }
figure b { display: block; } figure p { font-size: 14.5px; white-space: pre-line; }
.android p { display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
"""

# A button is cut when its words are wider than the button; a notification when its lines do not all show.
JS = """
window.report = () => {
  const cut = [];
  for (const span of document.querySelectorAll('.key span')) if (span.scrollWidth > span.clientWidth + 1) {
    span.parentElement.classList.add('cut');
    cut.push(`${span.closest('[data-width]').dataset.width}: button "${span.textContent}"`);
  }
  for (const p of document.querySelectorAll('.android p')) if (p.scrollHeight > p.clientHeight + 2) cut.push(`${p.closest('[data-width]').dataset.width}: a notification of ${p.textContent.length} characters`);
  return cut;
};
"""


def document(body: str) -> str:
    return f'<!doctype html><meta charset="utf-8"><style>{CSS}</style><body>{body}<script>{JS}</script></body>'


def page_html(page: dict) -> str:
    return document("".join(phone(page, width, pixels, theme) for theme in ("light", "dark") for width, pixels in WIDTHS))


def note_html(note: dict, pc: str) -> str:
    return document(cards(note, html.escape(pc), "light") + cards(note, html.escape(pc), "dark"))


def shoot(documents: list[str], folder: Path, names: list[str], faults: dict[int, int] | None = None) -> list[dict]:
    """Writes each document into `folder` and photographs it as <name>.png; returns {"cut": [...], "planted": kind | None} of each.
    `faults`: the number of a document -> which fault to plant into its picture."""
    folder.mkdir(parents=True, exist_ok=True)
    jobs = []
    for i, (name, text) in enumerate(zip(names, documents)):
        (folder / f"{name}.html").write_text(text, encoding="utf-8", errors="replace")
        jobs.append({"html": str(folder / f"{name}.html"), "png": str(folder / f"{name}.png")} | ({"fault": faults[i]} if i in (faults or {}) else {}))
    (folder / "jobs.json").write_text(json.dumps(jobs))
    subprocess.run(["node", str(HERE / "shoot.mjs"), str(folder / "jobs.json"), str(folder / "reports.json")], check=True, timeout=900)
    return json.loads((folder / "reports.json").read_text())
