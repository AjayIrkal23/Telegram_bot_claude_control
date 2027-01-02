"""Two, three and five PCs as processes of their own against faketelegram (numbers made small): each request is done once, on the PC that he
chose, also when a PC dies in the middle. Every process is ended by its id."""
import asyncio
import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import listen_tell
import panel
import views
from fakepcs import entry, listing, pcs
from faketelegram import FakeTelegram
from listenrig import BOARD, until

HERE = Path(__file__).resolve().parent
NAMES = ["girni", "mercy", "studio", "server", "laptop"]


class Office:
    """The PCs of one bot, each a process; `seeded` stand in the list from the start, whether they run or not."""

    def __init__(self, tg, folder, seeded, links=()):
        self.tg, self.folder, self.links, self.procs = tg, folder, list(links), {}
        tg.started.add(1)
        if seeded:
            self.write_list([(name, rank) for rank, name in enumerate(seeded)])

    def write_list(self, rows) -> None:
        entries = [entry(name, id=f"{rank:08x}", since=rank + 1) for name, rank in rows]
        self.tg.commands[BOARD] = listing(pcs(*entries))

    async def start(self, name: str, rank: int | None = None, **more) -> None:
        file = more.get("file", name)
        rank = NAMES.index(name) if rank is None else rank
        setup = {"url": self.tg.url, "me": name, "rank": rank, "folder": str(self.folder), "links": self.links, **more}
        (self.folder / f"{file}.pid").unlink(missing_ok=True)
        with (self.folder / f"{file}.err").open("a") as errors:
            self.procs[file] = await asyncio.create_subprocess_exec(sys.executable, "pcproc.py", json.dumps(setup), cwd=HERE,
                                                                    stdout=errors, stderr=errors)
        await until(lambda: (self.folder / f"{file}.pid").exists(), 30, f"{file} started: {self.errors(file)}")
        await asyncio.sleep(1)      # its first look: what comes after it has not "waited while no PC was on" (26.2, rule 6)

    def lines(self, file: str) -> list[list[str]]:
        log = self.folder / f"{file}.log"
        return [line.split(" ", 1) for line in log.read_text().splitlines()] if log.exists() else []

    def did(self, data: str, what: str = "done") -> list[str]:
        """The PCs whose handlers got this, once for each time."""
        return [file for file in self.procs for kind, *rest in self.lines(file) if kind == what and rest and rest[0].split(" ")[0] == data]

    def errors(self, file: str) -> str:
        path = self.folder / f"{file}.err"
        return path.read_text()[-2000:] if path.exists() else ""

    async def kill(self, file: str) -> None:
        self.procs[file].kill()
        await self.procs[file].wait()

    async def died(self, file: str) -> None:
        await asyncio.wait_for(self.procs[file].wait(), 20)

    async def end(self) -> None:
        for proc in self.procs.values():
            if proc.returncode is None:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), 10)
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()


def run(folder, test, seeded, links=()):
    async def go():
        async with FakeTelegram() as tg:
            office = Office(tg, folder, seeded, links)
            try:
                await test(tg, office)
            finally:
                await office.end()

    asyncio.run(go())


def tap(tg, name: str, key: str, kind: str = "x") -> str:
    data = f"{kind}:{views.tag(name)}:{key}"
    tg.tap(data)
    return data


def star(names) -> list:
    return [pair for other in names[1:] for pair in ([names[0], other], [other, names[0]])]


@pytest.mark.parametrize("count,links,taps", [(2, [], 60), (3, [], 200), (3, star(NAMES[:3]), 60), (3, [["girni", "mercy"]], 60), (5, [], 40)],
                         ids=["2 PCs", "3 PCs, 200 taps", "3 PCs, links of a star", "3 PCs, a half open link", "5 PCs"])
def test_taps_in_random_order_are_each_done_once_on_their_pc(tmp_path, count, links, taps):
    names, chance = NAMES[:count], random.Random(7)

    async def test(tg, office):
        for name in names:
            await office.start(name)
        sent = []
        for n in range(taps):                                       # every 13th takes a second: taps arrive in the middle of a change
            name, slow = chance.choice(names), "slow" if not n % 13 else ""
            sent.append((tap(tg, name, f"{n}{slow}", "y" if slow else "x"), name))
            await asyncio.sleep(chance.choice([0, 0, .05, .3]))
        await until(lambda: all(office.did(data) for data, _ in sent), 90, "all done")
        await asyncio.sleep(1.5)                                    # nothing comes a second time
        assert [(data, office.did(data)) for data, name in sent if office.did(data) != [name]] == []

    run(tmp_path, test, names, links)


def test_a_pc_that_dies_in_or_before_an_action_does_it_not_again_and_tells_him(tmp_path):
    async def test(tg, office):
        async def again():
            await office.start("girni", pause=.05)

        await again()
        look = tap(tg, "girni", "a-die")                           # dies inside a look, before Telegram has the confirming
        await office.died("girni")
        await again()
        assert office.did(look) == ["girni"], "what Telegram hands over again after the restart is not done again"
        later = tap(tg, "girni", "b")
        await until(lambda: office.did(later), 20)
        change = tap(tg, "girni", "c-die", "y")                    # dies inside a change
        await office.died("girni")
        await again()
        told = "girni stopped in the middle of: Stop a session. Look whether it was done."
        await until(lambda: told in tg.texts(), 20)
        never = tap(tg, "girni", "d-early", "y")                    # dies with the book written and nothing done
        await office.died("girni")
        await again()
        await until(lambda: tg.texts().count(told) == 2, 20)
        await asyncio.sleep(1)
        assert [office.did(data) for data in (look, later, change, never)] == [["girni"], ["girni"], ["girni"], []]
        assert tg.pending() == 0

    run(tmp_path, test, ["girni"])


def test_a_request_for_a_pc_that_is_off_is_refused_once_and_never_done_when_it_is_back(tmp_path):
    async def test(tg, office):
        await office.start("girni")
        await office.start("mercy")
        tg.say("gps")
        await until(lambda: office.did("gps"), 20)
        refused = tap(tg, "studio", "mark", "y")
        behind = tap(tg, "girni", "behind")
        await until(lambda: office.did(behind), 20)
        await office.start("studio")
        later = tap(tg, "studio", "later", "xr")                   # [Try again]: a PC that counts as silent gets its time again
        await until(lambda: office.did(later), 20)
        await asyncio.sleep(1.5)
        assert office.did(refused, "absent") == ["girni"] and office.did(refused) == [] and office.did(later) == ["studio"]

    run(tmp_path, test, NAMES[:3])


def test_the_later_of_two_pcs_with_one_name_takes_nothing_of_the_earlier_one(tmp_path):
    async def test(tg, office):
        office.write_list([("girni", 0), ("mercy", 1), ("mercy", 9)])
        await office.start("girni")
        await office.start("mercy", 9, file="twin")
        tg.say("gps")
        await until(lambda: office.did("gps"), 20)
        first = tap(tg, "mercy", "one")
        await until(lambda: office.did(first, "absent"), 20)
        await office.start("mercy")
        second = tap(tg, "mercy", "two", "xr")
        await until(lambda: office.did(second), 20)
        await asyncio.sleep(1.5)
        assert office.did(first) == [] and office.did(first, "absent") == ["girni"] and office.did(second) == ["mercy"]
        assert sum("is called mercy too" in text for text in tg.texts()) == 1

    run(tmp_path, test, [])


def test_the_command_that_brings_a_pc_back_can_be_copied(monkeypatch):
    """What the listener says about the list is sent as HTML: a name with markup stays text, only the command becomes code."""
    sent = []

    async def notify(bot, kept, text, *more, **kw):
        sent.append(text)
        return True

    monkeypatch.setattr(panel, "notify", notify)
    tells = listen_tell.Tells()
    tells.owner, tells.app = 1, SimpleNamespace(chat_data={1: {}}, bot=None)
    tells.book = SimpleNamespace(note=lambda *a: None)
    tells.pcs = SimpleNamespace(loses=lambda: True, off=True, me=SimpleNamespace(name="<lab>"))
    asyncio.run(tells.tell_board())
    assert sent == ["Another PC on this bot is called &lt;lab&gt; too. Give this one another name: <code>sudo vpc setup</code>.",
                    "&lt;lab&gt; was taken off the list of this bot. To bring it back: <code>sudo vpc setup</code>."]


def test_the_first_page_after_a_takeover_without_bye_says_that_another_pc_had_the_chat(tmp_path):
    async def test(tg, office):
        await office.start("girni")
        await office.start("mercy")
        first = tap(tg, "mercy", "one")
        await until(lambda: office.did(first), 20)
        await asyncio.sleep(5.5)                                    # 5 s after it began a PC writes that into the list
        await office.kill("mercy")
        tg.say("gps")
        await until(lambda: office.did("gps") == ["girni"] and tg.texts(), 20)
        assert tg.texts() == ["mercy had the chat and did not take this. If you had just started something there, look whether it was done."]

    run(tmp_path, test, NAMES[:2])


def test_two_that_listen_at_once_do_each_request_once(tmp_path):
    """mercy starts with a list that does not name girni, believes that it is alone, and listens beside it: 409 for both in turn.
    ABSENT is longer here than the 3 s for which Telegram may hold a 409 back, as the real 10 s are."""
    async def test(tg, office):
        await office.start("girni", absent=5)
        first = tap(tg, "girni", "one")
        await until(lambda: office.did(first), 20)
        await asyncio.sleep(5.5)                                    # after that girni writes into the list no more
        office.write_list([("mercy", 1)])
        await office.start("mercy", absent=5)
        await until(lambda: ["listening"] in office.lines("mercy"), 20)
        await asyncio.sleep(1)
        sent = [(tap(tg, name, str(n)), name) for n, name in enumerate(["girni", "mercy"] * 15)]
        await until(lambda: all(office.did(data) for data, _ in sent), 60, "all done")
        await asyncio.sleep(1.5)
        assert [(data, office.did(data)) for data, name in sent if office.did(data) != [name]] == []

    run(tmp_path, test, ["girni"])
