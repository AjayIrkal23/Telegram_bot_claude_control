"""Files of this PC that go into the chat, through the real agent (contracts 22.5): chat_files send and files.to_chat.
The bot's own program really runs and posts to a Bot API of the test's own."""
import asyncio
import json
import os

from test_agent_core_world import eventually
from test_chatfiles_world import here  # noqa: F401

from vpc.agent import chatlook, chatsend
from vpc.agent.areas import chatfiles as area
from vpc.tests.test_chatfiles_api import TOKEN


def test_marked_files_go_and_leave_a_line(here):
    async def work(w):
        for i in range(12):
            (w.home / f"CODE/api/n{i:02}.txt").write_text(f"{i}")
        w.yes()
        page = await w.find("CODE", "api")
        for number in (0, 1):
            for row in (await w.ask("open", id=page["id"], page=number))["rows"]:
                await w.ask("mark", id=row["id"])
        assert await w.ask("send", chat=1) == {"until": w.until, "sent": 12, "too_large": [], "failed": [], "why": ""}
        assert [len(names) for names in w.api.names()] == [10, 2] and {one["chat_id"] for one in w.api.sent} == {"1"}
        logged = [path for line in w.used() for path in line["items"]]
        assert logged == [str(w.home / f"CODE/api/n{i:02}.txt") for i in range(12)]  # every path, not only five
        assert "error" in await w.ask("send", chat=1)  # nothing is marked any more
        await w.ask("mark", id=page["rows"][0]["id"])
        for other in (2, -100, "1; x"):
            answer = await w.ask("send", chat=other)
            assert answer["sent"] == 0 and "owner" in answer["why"] and answer["failed"] == ["n00.txt"]
        assert len(w.api.sent) == 2
    here(work)


def test_what_is_too_large_and_what_failed(here, monkeypatch):
    async def work(w):
        with open(w.home / "Downloads/film.mp4", "wb") as file:
            file.truncate(50_000_001)
        w.yes()
        page = await w.find("Downloads")
        for row in page["rows"]:
            if row["type"] == "file":
                await w.ask("mark", id=row["id"])
        w.api.next = ["drop"]
        answer = await w.ask("send", chat=1)
        assert (answer["sent"], answer["too_large"], answer["failed"]) == (0, ["film.mp4"], ["report.pdf"])
        assert "line to Telegram broke" in answer["why"]
        assert (await w.ask("open"))["marked"] == {"n": 1, "bytes": 400}  # still marked, to try again
        assert (await w.ask("send", chat=1))["sent"] == 1
        monkeypatch.setattr(chatlook, "MOST", 1)
        page = await w.find("Downloads")
        await w.ask("mark", id=page["rows"][-1]["id"])
        assert "error" in await w.ask("mark", id=page["rows"][-2]["id"])
    here(work)


def test_the_end_of_the_yes_stops_what_is_on_its_way(here):
    async def work(w):
        for i in range(12):
            (w.home / f"CODE/api/n{i:02}.txt").write_text("x")
        w.yes()
        page = await w.find("CODE", "api")
        for number in (0, 1):
            for row in (await w.ask("open", id=page["id"], page=number))["rows"]:
                await w.ask("mark", id=row["id"])
        w.api.next = ["slow"]
        sending = asyncio.ensure_future(w.ask("send", chat=1))
        await eventually(lambda: w.api.asked)
        assert "already" in (await w.ask("send", chat=1))["error"]                              # a second tap
        w.no()
        answer = await asyncio.wait_for(sending, 10)
        assert answer["until"] is None and answer["sent"] == 0 and len(answer["failed"]) == 12
        assert w.api.asked == ["sendMediaGroup"] and w.api.sent == []  # the second album never began
        assert await w.ask("open") == {"until": None}
    here(work)


def test_he_takes_the_yes_back_in_the_middle_of_a_file(here):
    """The chat gets no half file and a word about it; what he sends from the app himself at that moment goes on."""
    async def work(w):
        (w.home / "Downloads/film.mp4").write_bytes(b"x" * 5_000_000)
        w.yes()
        page = await w.find("Downloads")
        await w.ask("mark", id=next(row["id"] for row in page["rows"] if row["name"] == "film.mp4"))
        b = await w.browser(unlocked=True)
        w.api.next = ["slow", "slow"]
        await b.req("files.to_chat", items=[str(w.home / "Downloads/report.pdf")])
        await eventually(lambda: len(w.api.asked) == 1)
        sending = asyncio.ensure_future(w.ask("send", chat=1))
        await eventually(lambda: len(w.api.asked) == 2)
        w.taken_back()
        assert await asyncio.wait_for(sending, 5) == {"until": None, "sent": 0, "too_large": [], "failed": ["film.mp4"],
                                                      "why": chatsend.OVER}
        await asyncio.sleep(1.2)                                                                # longer than one look
        assert w.api.sent == [] and [job["state"] for job in w.app.jobs.rows()] == ["running"]
        w.yes()                                                                                 # nothing goes on by itself
        assert (await w.ask("open"))["marked"] == {"n": 0, "bytes": 0} and len(w.api.asked) == 2
        w.no()
        await eventually(lambda: w.app.jobs.rows()[0]["state"] == "failed")
    here(work)


def test_the_yes_is_asked_for_before_each_message(here):
    async def work(w):
        for i in range(12):
            (w.home / f"CODE/api/n{i:02}.txt").write_text("x")
        w.yes()
        page = await w.find("CODE", "api")
        for number in (0, 1):
            for row in (await w.ask("open", id=page["id"], page=number))["rows"]:
                await w.ask("mark", id=row["id"])
        given, real = [], w.root.answers["read"]

        def read(message):              # it ends while the first album is on its way, and that one is quick
            given.append(1)
            if len(given) > 2:
                w.until = None
            return real(message)
        w.root.answers["read"] = read
        answer = await w.ask("send", chat=1)
        assert (answer["sent"], answer["failed"], answer["until"]) == (10, ["n10.txt", "n11.txt"], None)
        assert [len(names) for names in w.api.names()] == [10]
    here(work)


def test_send_to_chat_from_the_app(here):
    async def work(w):
        b = await w.browser(unlocked=True)
        report, second = str(w.home / "Downloads/report.pdf"), str(w.home / "bot.env")
        answer = await b.req("files.to_chat", items=[report, second, report])
        assert set(answer["data"]) == {"job"}
        done = await b.until(lambda m: m["t"] == "job" and m["job"]["state"] != "running")
        assert (done["job"]["state"], done["job"]["title"]) == ("done", "Send 2 files to the chat")
        assert w.api.names() == [["report.pdf", "bot.env"]] and w.api.sent[0]["chat_id"] == "1"
        assert w.used() == [{"items": [report, second]}] and w.root.lines()[-1]["sid"] == b.ready["sid"]
        for bad in (str(w.home / "Downloads"), str(w.home / "gone"), str(w.home / "Downloads/link")):
            answer = await b.req("files.to_chat", items=[report, bad])
            assert answer["code"] == "refused" and answer["extra"] == {"names": [os.path.basename(bad)]}
        w.api.next = ["drop"]
        await b.req("files.to_chat", items=[report])
        failed = (await b.until(lambda m: m["t"] == "job" and m["job"]["state"] == "failed"))["job"]
        assert "Not sent: report.pdf" in failed["line"] and TOKEN not in json.dumps(b.seen) + failed["line"]
        w.root.unlocked.clear()
        assert (await b.req("files.to_chat", items=[report]))["code"] == "locked"
        assert len(w.api.sent) == 1
    here(work)


def test_lock_everything_ends_send_to_chat(here):
    async def work(w):
        b = await w.browser(unlocked=True)
        w.api.next = ["slow"]
        await b.req("files.to_chat", items=[str(w.home / "Downloads/report.pdf")])
        await eventually(lambda: w.api.asked)
        await b.close()                                                                         # a closed app does not
        await asyncio.sleep(1.2)
        assert [job["state"] for job in w.app.jobs.rows()] == ["running"]
        w.no()
        await eventually(lambda: w.app.jobs.rows()[0]["state"] == "failed")
        assert w.api.sent == []
    here(work)


def test_without_a_bot_there_is_no_way_out(here):
    async def work(w):
        assert await area.caps(w.app.ctx) == {"chat": bool(w.config.get("bot"))}
        b = await w.browser(unlocked=True)
        assert (await b.req("files.to_chat", items=[str(w.home / "bot.env")]))["code"] == "not_supported"
        w.yes()
        page = await w.find("Downloads")
        await w.ask("mark", id=page["rows"][-1]["id"])
        assert "There is no bot on mercy" in (await w.ask("send", chat=1))["why"]
    here(work, bot=None)
    here(work, bot={"env": "/nowhere/.env"})
