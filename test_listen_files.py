"""What he sends while no PC listens (a deploy, a crash, no network): the files are kept and asked about once, an old tap is not carried out, an old
command is named and not done. The real application and the real listener against faketelegram.py."""
import asyncio
import time

from telegram.ext import Application

import book as books
import bot
import listener
import panel
import pcs_ui
from agent import mark
from fakechat import SESSION
from fakefiles import pcs, waiting  # noqa: F401
from fakepcs import entry, pcs as list_of
from faketelegram import FakeTelegram
from listen_tell import OLD_TAP
from listenrig import TOKEN, quicken, until

HIM = {"id": 1, "is_bot": False, "first_name": "Owner"}


def test_files_that_waited_are_kept_and_nothing_old_is_carried_out(pcs, monkeypatch, tmp_path):
    quicken(monkeypatch)
    pcs[0].answers |= {"session": SESSION, "stop": None}

    async def run():
        async with FakeTelegram() as tg:
            tg.started.add(1)
            then = int(time.time()) - 3600

            def document(number: int) -> None:
                sent = {"file_id": f"f{number}", "file_unique_id": "u", "file_name": f"n{number}.pdf", "file_size": 2000}
                tg.push(message=tg._message(1, number, date=then, document=sent, **{"from": HIM}))

            document(5)
            tg.tap(f"y:mercy:{mark('rc-api')}:abc")
            tg.say("/status", date=then)
            document(8)
            app = bot.build(Application.builder().token(TOKEN).base_url(f"{tg.url}/bot").updater(None).read_timeout(1)
                            .get_updates_read_timeout(1).connect_timeout(1).pool_timeout(1))
            found = listener.Listener(app, list_of(entry("mercy")), book=books.Book(tmp_path / "book.sqlite"), wake=asyncio.Event(),
                                      on_listen=bot.on_listen, left=panel.left, absent=pcs_ui.absent)
            stop = asyncio.Event()
            serving = asyncio.create_task(found.serve(stop))
            await until(lambda: any("2 files" in text for text in tg.texts()), what=str(tg.texts()))
            await until(lambda: any("While no PC was on you sent: /status" in text for text in tg.texts()) and tg.answered)
            stop.set()
            await serving
            return tg

    tg = asyncio.run(run())
    assert [f["file_id"] for q in waiting() for f in q["files"]] == ["f5", "f8"]
    assert [a.get("text") for a in tg.answered] == [OLD_TAP] and not pcs[0].did("stop")
    assert not any("Status" in text for text in tg.texts())                       # the old command drew no page
