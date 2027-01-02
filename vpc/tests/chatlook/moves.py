"""What no button leads to: typed words, files he sends, a PC that takes nothing, and what stands beside the panel. Each draws
with the bot's own code; the walk then presses what came."""
import asyncio
from contextlib import suppress
from types import SimpleNamespace

import files_kept
import guard_ui
import login_views
import panel
import pcs_ui
import vpc_menu
from pcs import PCS
from ui import tag

BIG = ("video", "a-very-long-name-of-a-film-that-goes-on.mp4", 30_000_000)


async def words(walk) -> None:
    """A search on a PC, the code of a login that waits no more, and the words of a login."""
    await walk.chat.command("/start")
    await walk.press(f"m:{tag(walk.pcs[0].name)}", walk.chat.panel_id, walk.keep())
    await walk.typed("a")                       # many folders match
    await walk.typed("abc123def456#made-up")
    for switch in [p for p in walk.seen.presses if p["data"].startswith("al:") and p["scene"] == walk.name][:2]:
        await walk.press(switch["data"], walk.chat.panel_id, walk.keep())
        for text in ("not an address", "me@example.com", "abc123def456#made-up"):
            await walk.typed(text)
    await walk.empty()


async def sends(walk) -> None:
    """The question where files go and what follows: one is cancelled first, one file does not go in, one is too large."""
    for pc in walk.pcs:
        pc.trouble = [RuntimeError("The disk is full.")]
    for files, first_tap in ((("report.pdf", BIG), None), (("report.pdf",), "fx:"), (("report.pdf",), "taken"), ((BIG,), None)):
        await walk.chat.command("/start")
        with suppress(Exception):
            await walk.chat.send(*files)
        await asyncio.sleep(0.05)
        await walk.settle()
        page = walk.keep()
        datas = [b["data"] for m in page for row in m["rows"] for b in row if b["data"]]
        if first_tap == "taken" and (question := next((d.split(":")[2] for d in datas if d.startswith("fq:")), None)):
            files_kept.change(1, question, state="busy", by=walk.pcs[-1].name)      # another PC brings them now
        for data in [d for d in datas if d.startswith("fq:" if first_tap == "taken" else first_tap or "\n")]:
            await walk.press(data, walk.chat.panel_id, page)
        await walk.empty()


async def absent(walk) -> None:
    """A PC that does not take what is for it (pcs_ui.py): a tap, a change and /lock."""
    app = SimpleNamespace(chat_data={1: walk.chat.ctx.chat_data}, bot=walk.chat)

    async def answer(text=None, show_alert=False):
        return None

    for pc in [one for one in walk.pcs[1:] if not one.answers]:
        for data, text in ((f"m:{tag(pc.name)}", None), (f"so:{tag(pc.name)}:5:abc", None), (None, "/lock")):
            if text and vpc_menu.installed():       # with the app here, /lock is done here
                continue
            PCS.me = PCS.named(walk.pcs[0].name)
            await walk.chat.command("/start")
            query = data and SimpleNamespace(data=data, message=SimpleNamespace(message_id=walk.chat.panel_id), answer=answer)
            await pcs_ui.absent(app, walk.chat._update(walk.chat._his(text) if text else None, query), PCS.named(pc.name))
            await walk.settle()
            walk.keep()
            await walk.empty()


async def beside(walk) -> None:
    """A note, the button for a question he left open, and an alert of Face Guard."""
    first = walk.pcs[0].name
    PCS.me = PCS.named(first)
    own = panel.panel_for(walk.chat.ctx, 1)
    await walk.chat.command("/start")
    await panel.notify(walk.chat, own, login_views.claude_note(first, "ok"))
    files_kept.waits(own, {"id": "0000aaaa", "files": [{"name": "report.pdf", "size": 1000}]})
    await walk.chat.command("/start")
    walk.chat._add(f"{first}: a face that is not known", guard_ui.guard_buttons(), old=False, fixed=False, mine=False, kw={})
    walk.keep()
    await walk.empty()
    # The menu has /guard while any PC has Face Guard: with the chat on one that has none, the page says so.
    for pc in [one for one in walk.pcs[1:2] if one.answers]:
        PCS.me = PCS.named(pc.name)
        await walk.chat.command("/guard")
        walk.keep()
        await walk.empty()
