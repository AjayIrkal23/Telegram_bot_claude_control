"""Files and the chat, what a second reader found: nothing goes twice, a yes that he makes longer ends nothing, a Lock
everything at the first moment counts, and what did not go is said with its reason and in a line that can be read."""
import asyncio
import os
import time

from test_agent_core_world import eventually
from test_chatfiles_world import here  # noqa: F401

from vpc.agent import chatsend
from vpc.agent.areas import chatfiles as area


async def mark(w, folder: str, *names: str) -> None:
    for row in (await w.find(*folder.split("/")))["rows"]:
        if row["name"] in names:
            await w.ask("mark", id=row["id"])


async def done_job(b) -> dict:
    return (await b.until(lambda m: m["t"] == "job" and m["job"]["state"] != "running"))["job"]


def test_of_two_files_with_one_name_only_the_one_that_did_not_go_stays_marked(here, monkeypatch):
    async def work(w):
        first, second, real = w.home / "CODE/notes.txt", w.home / "Downloads/notes.txt", chatsend.message
        first.write_text("first")
        second.write_text("second")
        w.yes()
        await mark(w, "CODE", "notes.txt")
        await mark(w, "Downloads", "notes.txt")

        async def unreadable(ctx, group, chat):
            first.chmod(0)
            return await real(ctx, group, chat)
        monkeypatch.setattr(chatsend, "message", unreadable)
        answer = await w.ask("send", chat=1)
        assert (answer["sent"], answer["failed"]) == (1, ["notes.txt"])
        monkeypatch.setattr(chatsend, "message", real)
        first.chmod(0o600)
        assert (await w.ask("send", chat=1))["sent"] == 1                                       # "Try again"
        assert sorted(data for one in w.api.sent for _, data in one["files"]) == [b"first", b"second"]
    here(work)


def test_a_yes_that_he_makes_longer_does_not_end_what_is_on_its_way(here):
    """The page has the button "Allow it for 15 minutes from now", and vpc-root gives each yes another word."""
    async def work(w):
        w.yes()
        await mark(w, "Downloads", "report.pdf")
        w.api.next = ["slow"]
        sending = asyncio.ensure_future(w.ask("send", chat=1))
        await eventually(lambda: w.api.asked)
        w.yes()
        await asyncio.sleep(2.2)                                                                # two looks
        assert not sending.done()
        w.no()                                                                                  # and still ends with a lock
        w.yes()
        answer = await asyncio.wait_for(sending, 5)
        assert (answer["sent"], answer["why"]) == (0, chatsend.OVER) and w.api.sent == []
    here(work)


def test_lock_everything_right_after_the_tap(here):
    """vpc-root has said that he is unlocked, and locks before the agent asks for `locks`: the new ones must not count."""
    async def work(w):
        read = w.root.answers["read"]

        def locks_first(message):
            if w.root.unlocked:
                w.no()
                w.root.unlocked.clear()
                w.root.event("lock_all")
            return read(message)
        b = await w.browser(unlocked=True)
        w.root.answers["read"] = locks_first
        answer = await b.req("files.to_chat", items=[str(w.home / "Downloads/report.pdf")])
        assert answer.get("code") == "locked", answer
        assert w.app.jobs.rows() == [] and w.api.asked == []
    here(work)


def test_a_second_tap_in_the_app_joins_the_job_that_runs(here):
    """The answer to the first one got lost on the way to his phone."""
    async def work(w):
        phone, laptop = await w.browser(unlocked=True), await w.browser("laptop", unlocked=True)
        items = [str(w.home / "Downloads/report.pdf"), str(w.home / "bot.env")]
        w.api.next = ["slow"]
        answers = list(await asyncio.gather(*(b.req("files.to_chat", items=items) for b in (phone, laptop))))
        await eventually(lambda: w.api.asked)
        answers.append(await phone.req("files.to_chat", items=items))
        assert len({answer["data"]["job"] for answer in answers}) == 1 == len(w.app.jobs.rows())
        other = await phone.req("files.to_chat", items=items[:1])                               # something else is not it
        assert other["data"]["job"] != answers[0]["data"]["job"]
        w.api.release.set()
        await eventually(lambda: all(job["state"] != "running" for job in w.app.jobs.rows()))
        again = await phone.req("files.to_chat", items=items)                                   # nor is one that has ended
        assert again["data"]["job"] not in (other["data"]["job"], answers[0]["data"]["job"])
    here(work)


def test_a_program_that_cannot_be_started_does_not_hide_what_has_gone(here, monkeypatch):
    """No memory for another process, say: the first album is through, and must neither be lost from the answer nor go again."""
    async def work(w):
        for i in range(12):
            (w.home / f"CODE/api/n{i:02}.txt").write_text("x")
        w.yes()
        page = await w.find("CODE", "api")
        for number in (0, 1):
            for row in (await w.ask("open", id=page["id"], page=number))["rows"]:
                await w.ask("mark", id=row["id"])
        real, runs = chatsend.run, []

        async def second_fails(*args):
            runs.append(1)
            if len(runs) == 2:
                raise BlockingIOError(11, "Resource temporarily unavailable")
            return await real(*args)
        monkeypatch.setattr(chatsend, "run", second_fails)
        answer = await w.ask("send", chat=1)
        assert (answer.get("sent"), answer.get("failed")) == (10, ["n10.txt", "n11.txt"]), answer
        assert "Resource" not in answer["why"] and answer["why"]
        assert (await w.ask("open"))["marked"]["n"] == 2
        assert (await w.ask("send", chat=1))["sent"] == 2 and [len(names) for names in w.api.names()] == [10, 2]
    here(work)


def test_what_cannot_be_read_or_has_gone_says_why(here):
    async def work(w):
        report = w.home / "Downloads/report.pdf"
        report.chmod(0)
        b = await w.browser(unlocked=True)
        await b.req("files.to_chat", items=[str(report)])
        assert (await done_job(b))["line"] == f"0 of 1 sent. Not sent: report.pdf. {chatsend.UNREAD}"
        w.yes()
        await mark(w, "Downloads", "report.pdf")
        report.unlink()
        for name, there in (("report.pdf", None), ("report.pdf (empty)", b""), (None, b"written by now")):
            if there is not None:
                report.write_bytes(there)
            answer = await w.ask("send", chat=1)                # each one after the first is a tap on "Try again"
            assert (answer["until"], answer["failed"]) == (w.until, [name] if name else [])
            assert answer["why"] == (chatsend.UNREAD if name else "")
        assert w.api.names() == [["report.pdf"]] and (await w.ask("open"))["marked"]["n"] == 0
    here(work)


def test_try_again_is_not_offered_when_another_yes_has_no_marks(here):
    """The chat shows the button while the answer has a time in `until`."""
    async def work(w):
        w.yes()
        await mark(w, "Downloads", "report.pdf")
        w.api.next = ["drop"]
        real, asked = w.root.answers["read"], []

        def longer(message):
            asked.append(1)
            if len(asked) == 3:                                 # asked for the request, for the message, and at the end
                w.yes()
            return real(message)
        w.root.answers["read"] = longer
        answer = await w.ask("send", chat=1)
        assert (answer["failed"], answer["until"]) == (["report.pdf"], None)
        assert (await w.ask("open"))["until"] == w.until
    here(work)


def test_a_file_that_is_emptied_on_the_way_stays_marked(here, monkeypatch):
    async def work(w):
        report, real = w.home / "Downloads/report.pdf", chatsend.message

        async def emptied(ctx, group, chat):
            report.write_bytes(b"")
            return await real(ctx, group, chat)
        monkeypatch.setattr(chatsend, "message", emptied)
        w.yes()
        await mark(w, "Downloads", "report.pdf")
        assert (await w.ask("send", chat=1))["failed"] == ["report.pdf (empty)"]
        assert (await w.ask("open"))["marked"]["n"] == 1
    here(work)


def test_a_send_after_the_lock_is_not_the_one_that_the_lock_ends(here):
    """The first one is still being ended when he has unlocked and tapped again."""
    async def work(w):
        b, items = await w.browser(unlocked=True), [str(w.home / "Downloads/report.pdf")]
        w.api.next = ["slow"]
        first = (await b.req("files.to_chat", items=items))["data"]["job"]
        await eventually(lambda: w.api.asked)
        w.no()
        second = (await b.req("files.to_chat", items=items))["data"]["job"]
        await eventually(lambda: all(job["state"] != "running" for job in w.app.jobs.rows()))
        assert {job["id"]: job["state"] for job in w.app.jobs.rows()} == {first: "failed", second: "done"}
        assert w.api.names() == [["report.pdf"]]
    here(work)


def test_folders_that_he_allows_at_once_are_all_kept(here, monkeypatch):
    async def work(w):
        real, folders = area.read_json, [w.home / f"f{i}" for i in range(6)]

        def slow(*args):
            found = real(*args)
            time.sleep(0.05)                    # long enough for another one to read the same list
            return found
        monkeypatch.setattr(area, "read_json", slow)
        for path in folders:
            path.mkdir()
        b = await w.browser(unlocked=True)
        for path in folders:                    # one socket reads one message after the other, and works on all at once
            await b.send(t="req", id=int(path.name[1:]) + 100, act="chat.folder", args={"path": str(path), "on": True})
        answers = [await b.until(lambda m, n=n: m["t"] == "res" and m["id"] == n + 100) for n in range(6)]
        assert max(len(answer["data"]["folders"]) for answer in answers) == 6
    here(work)


def test_many_long_names_leave_room_for_the_reason(here):
    async def work(w):
        items = []
        for i in range(50):
            path = w.home / "CODE/api" / (f"{i:02}" + "ಫ" * 80)
            path.write_text("x")
            items.append(str(path))
        b = await w.browser(unlocked=True)
        w.api.next = ["drop"] * 5
        await b.req("files.to_chat", items=items)
        line = (await done_job(b))["line"]
        assert line.startswith("0 of 50 sent. Not sent: 00ಫ") and " and 40 more. The line to Telegram broke" in line
        assert len(line) < 800
        for path in items:
            os.truncate(path, 0)
        refused = await b.req("files.to_chat", items=items)
        assert len(refused["msg"]) < 900 and " and 40 more. It takes" in refused["msg"], refused["msg"]
        assert len(refused["extra"]["names"]) == 50
    here(work)


def test_a_folder_that_became_a_link_goes_from_the_list_alone(here):
    """He has moved the folder to a larger disk, left a link in its old place, and allowed the new one."""
    async def work(w):
        old, new = w.home / "CODE", w.home / "Large"
        b = await w.browser(unlocked=True)
        await b.req("chat.folder", path=str(old), on=True)
        old.rename(new)
        old.symlink_to(new)
        assert (await b.req("chat.folder", path=str(new), on=True))["data"] == {"folders": [str(old), str(new)]}
        assert (await b.req("chat.folder", path=str(old), on=False))["data"] == {"folders": [str(new)]}
        assert (await b.req("chat.folder", path=str(old), on=False))["data"] == {"folders": []}  # now it stands for the new
    here(work)
