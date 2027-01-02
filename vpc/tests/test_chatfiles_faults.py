"""Files and the chat when something happens in between or is unusual: a mark during a send, a file that grows, the end
of the yes at the last moment, vpc-root gone, a full disk, a folder name that is no UTF-8."""
import asyncio
import errno
import os

import pytest
from test_agent_core_world import eventually
from test_chatfiles_world import here  # noqa: F401

from vpc.agent import chatsend
from vpc.agent.areas import chatfiles as area
from vpc.agent.context import VpcError
from vpc.common.protocol import b64u


async def done_job(b) -> dict:
    return (await b.until(lambda m: m["t"] == "job" and m["job"]["state"] != "running"))["job"]


def test_what_he_marks_while_a_send_is_on_its_way_stays_marked(here, monkeypatch):
    async def work(w):
        (w.home / "Downloads/second.txt").write_text("2")
        w.yes()
        rows = {row["name"]: row["id"] for row in (await w.find("Downloads"))["rows"]}
        await w.ask("mark", id=rows["report.pdf"])
        gate, waiting, real = asyncio.Event(), [], chatsend.message

        async def held(ctx, group, chat):
            waiting.append(group)
            await gate.wait()
            return await real(ctx, group, chat)
        monkeypatch.setattr(chatsend, "message", held)
        sending = asyncio.ensure_future(w.ask("send", chat=1))
        await eventually(lambda: waiting)
        await w.ask("mark", id=rows["second.txt"])
        gate.set()
        assert (await sending)["sent"] == 1
        assert (await w.ask("open"))["marked"] == {"n": 1, "bytes": 1}
    here(work)


def test_a_file_that_grows_past_the_limit_on_the_way_is_named(here, monkeypatch):
    """A log or a download that is still being written: the bot's program sees more than the agent saw."""
    async def work(w):
        report, real = w.home / "Downloads/report.pdf", chatsend.message

        async def grows(ctx, group, chat):
            os.truncate(report, 50_000_001)
            return await real(ctx, group, chat)
        monkeypatch.setattr(chatsend, "message", grows)
        b = await w.browser(unlocked=True)
        await b.req("files.to_chat", items=[str(report), str(w.home / "bot.env")])
        job = await done_job(b)
        assert job["state"] == "failed" and job["line"] == ("1 of 2 sent. Not sent: report.pdf. "
                                                                 "The chat takes files of up to 50 MB.")
        os.truncate(report, 4)
        w.yes()
        page = await w.find("Downloads")
        await w.ask("mark", id=next(row["id"] for row in page["rows"] if row["name"] == "report.pdf"))
        answer = await w.ask("send", chat=1)
        assert (answer["sent"], answer["too_large"], answer["failed"]) == (0, ["report.pdf"], [])
    here(work)


@pytest.mark.parametrize("gone", [False, True])
def test_what_has_gone_when_the_yes_ends_is_counted(gone):
    """The message is through while vpc-root is being asked, and the answer is no, or none."""
    async def run():
        ended = asyncio.Event()

        async def message():
            await ended.wait()
            return {"sent": 1}

        async def still() -> bool:
            ended.set()
            await asyncio.sleep(0.05)
            if gone:
                raise VpcError("failed", "It does not answer.")
            return False
        assert await chatsend.while_allowed(still, message()) == {"sent": 1}
    asyncio.run(asyncio.wait_for(run(), 10))


def test_vpc_root_that_is_gone_at_the_end_does_not_swallow_what_went(here, monkeypatch):
    async def work(w):
        w.yes()
        page = await w.find("Downloads")
        await w.ask("mark", id=page["rows"][-1]["id"])
        read, message, through = w.root.answers["read"], chatsend.message, []

        async def told(ctx, group, chat):
            answer = await message(ctx, group, chat)
            through.append(group)       # vpc-root goes away when the program has ended
            return answer
        monkeypatch.setattr(chatsend, "message", told)
        w.root.answers["read"] = lambda asked: VpcError("failed", "It does not answer.") if through else read(asked)
        answer = await w.ask("send", chat=1)
        assert (answer.get("sent"), answer.get("until"), answer.get("failed")) == (1, None, []), answer
    here(work)


def test_lock_everything_while_send_to_chat_is_being_prepared(here, monkeypatch):
    async def work(w):
        real, looks = area.albums, []

        def slow(paths):
            if not looks:               # once, during the first look at the files
                w.no()
            looks.append(paths)
            return real(paths)
        monkeypatch.setattr(area, "albums", slow)
        b = await w.browser(unlocked=True)
        await b.req("files.to_chat", items=[str(w.home / "Downloads/report.pdf")])
        assert (await done_job(b))["state"] == "failed" and w.api.sent == []
    here(work)


def test_an_empty_file_is_refused_in_words_that_fit(here):
    async def work(w):
        (w.home / "Downloads/empty.txt").touch()
        b = await w.browser(unlocked=True)
        answer = await b.req("files.to_chat", items=[str(w.home / "Downloads/empty.txt")])
        assert answer["code"] == "refused" and "no empty files" in answer["msg"], answer
    here(work)


def test_nothing_chosen_is_no_job_that_ends_well(here):
    async def work(w):
        b = await w.browser(unlocked=True)
        assert (await b.req("files.to_chat", items=[]))["code"] == "bad_args" and w.app.jobs.rows() == []
    here(work)


def test_a_full_disk_says_so_when_a_folder_is_allowed(here, monkeypatch):
    async def work(w):
        def full(path, data):
            raise OSError(errno.ENOSPC, "No space left on device")
        monkeypatch.setattr(area, "write_json", full)
        b = await w.browser(unlocked=True)
        answer = await b.req("chat.folder", path=str(w.home / "CODE"), on=True)
        assert answer["msg"] == "The disk is full.", answer
    here(work)


def test_a_folder_whose_name_is_no_utf8_can_be_taken_off_the_list(here):
    """The page Files for the chat has only the name as it is shown."""
    async def work(w):
        odd = os.fsencode(w.home) + b"/caf\xe9"
        os.mkdir(odd)
        b = await w.browser(unlocked=True)
        [shown] = (await b.req("chat.folder", path_b=b64u(odd), on=True))["data"]["folders"]
        assert (await b.req("chat.folder", path=shown, on=False))["data"] == {"folders": []}
    here(work)
