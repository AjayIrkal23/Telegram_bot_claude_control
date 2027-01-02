"""The journal as a busy PC gives it: a search while following, a journalctl that dies under way, a damaged file. A
program of the test's own stands for journalctl wherever one is started; the pages come from `ctx.run`."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

from vpc.agent.system import journal
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx


def entry(message, cursor, t):
    return json.dumps({"__CURSOR": cursor, "__REALTIME_TIMESTAMP": str(t), "PRIORITY": "6", "MESSAGE": message})


def fake(folder: Path, monkeypatch, *runs: tuple) -> list[str]:
    """The n-th start does runs[n] (the last one again after that): (lines, exit code or None to stay, last words).
    What each start was asked is kept in `asked.jsonl`."""
    (folder / "plan.json").write_text(json.dumps(runs))
    script = folder / "journalctl.py"
    script.write_text(
        "import json, sys, time\n"
        f"folder = {str(folder)!r}\n"
        "plan = json.load(open(folder + '/plan.json'))\n"
        "with open(folder + '/asked.jsonl', 'a') as log: log.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "n = sum(1 for _ in open(folder + '/asked.jsonl')) - 1\n"
        "lines, code, said = plan[min(n, len(plan) - 1)]\n"
        "for cursor, text in lines:\n"
        "    print(json.dumps({'__CURSOR': cursor, '__REALTIME_TIMESTAMP': '9', 'MESSAGE': text}))\n"
        "sys.stdout.flush()\n"
        "if code is None: time.sleep(60)\n"
        "sys.stderr.write(said)\n"
        "sys.exit(code)\n")
    argv = [sys.executable, str(script)]
    monkeypatch.setattr(journal, "JOURNALCTL", argv)
    monkeypatch.setattr(journal, "AGAIN", 0.0, raising=False)
    return argv


def asked(folder: Path) -> list[list[str]]:
    return [json.loads(line) for line in (folder / "asked.jsonl").read_text().splitlines()]


def follow(ctx, args, until: int = 0) -> list[dict]:
    """The batches of a follow: until the program ends it, or until `until` rows have come."""
    got = []

    async def body():
        enough = asyncio.Event()

        async def emit(data):
            got.append(data)
            if until and sum(len(b["rows"]) for b in got) >= until:
                enough.set()
        task = asyncio.ensure_future(journal.run(ctx, args, emit))
        done = asyncio.ensure_future(enough.wait())
        await asyncio.wait({task, done}, timeout=20, return_when=asyncio.FIRST_COMPLETED)
        assert task.done() or done.done(), got
        for one in (task, done):
            one.cancel()
        finished, _ = await asyncio.wait({task, done})
        if task in finished and not task.cancelled():
            task.result()
    asyncio.run(body())
    return got


def pages(argv, newest: str, page: str, code: int = 0, said: str = "") -> FakeCtx:
    """`newest`: what `-n 1` answers; `page`: what the reverse search answers."""
    return FakeCtx(runs=[([*argv, "-q", "-n", "1"], newest), ([*argv, "-q", "--reverse"], code, page, said)])


def test_a_search_while_following_looks_at_the_whole_journal_not_at_its_last_lines(tmp_path, monkeypatch):
    argv = fake(tmp_path, monkeypatch, ([["s=9", "fresh cat"]], None, ""))
    page = entry("new cat", "s=5", 500) + "\n" + entry("old cat", "s=2", 200) + "\n"
    ctx = pages(argv, entry("dog", "s=7", 700), page)
    got = follow(ctx, {"q": "cat", "follow": True}, until=3)
    assert [r["msg"] for b in got for r in b["rows"]] == ["old cat", "new cat", "fresh cat"]
    assert got[0]["cursor"] == "s=2"                        # "Load earlier" goes on behind the oldest found
    [started] = asked(tmp_path)
    assert "--after-cursor=s=7" in started                  # behind all that the search has seen
    assert started[started.index("-n") + 1] == "all" and "--grep=cat" in started


def test_the_place_to_go_on_from_is_one_of_the_same_unit(tmp_path, monkeypatch):
    """Behind a cursor of another unit journalctl up to systemd 255 leaves out the first line that fits (girni)."""
    argv = fake(tmp_path, monkeypatch, ([["s=9", "fresh cat"]], None, ""))
    ctx = pages(argv, entry("dog", "s=7", 700), "", 1)
    follow(ctx, {"q": "cat", "follow": True, "unit": "ssh.service", "priority": "err", "boot": 0}, until=1)
    newest = ctx.commands(*argv, "-q", "-n", "1")[0]
    assert newest[newest.index("-u") + 1] == "ssh.service" and newest[newest.index("-p") + 1] == "err"
    assert newest[newest.index("-b") + 1] == "0"
    assert not any(word.startswith("--grep") for word in newest)            # or it would take as long as the search


def test_a_journalctl_that_dies_in_the_middle_of_a_line_repeats_none(tmp_path, monkeypatch):
    fake(tmp_path, monkeypatch, ([["s=1", "one"], ["s=2", "two"]], 1, "Bad message\n"), ([["s=3", "three"]], None, ""))
    script = tmp_path / "journalctl.py"
    half = "if n == 0: print('{\"MESSAGE\": \"cut', end='')\n"
    script.write_text(script.read_text().replace("sys.stdout.flush()\n", half + "sys.stdout.flush()\n"))
    got = follow(FakeCtx(), {"follow": True}, until=3)
    assert [r["msg"] for b in got for r in b["rows"]] == ["one", "two", "three"]
    assert "--after-cursor=s=2" in asked(tmp_path)[1]


def test_a_search_that_finds_nothing_yet_still_follows_from_now(tmp_path, monkeypatch):
    argv = fake(tmp_path, monkeypatch, ([["s=9", "the first cat"]], None, ""))
    got = follow(pages(argv, entry("dog", "s=7", 700), "", 1), {"q": "cat", "follow": True}, until=1)
    assert got[0] == {"rows": [], "skipped": 0, "cursor": None}
    assert [r["msg"] for b in got for r in b["rows"]] == ["the first cat"]
    assert "--after-cursor=s=7" in asked(tmp_path)[0]


def test_without_an_end_of_the_journal_to_start_from_no_old_line_is_searched_again(tmp_path, monkeypatch):
    argv = fake(tmp_path, monkeypatch, ([["s=9", "cat"]], None, ""))
    follow(pages(argv, "", "", 1), {"q": "cat", "follow": True}, until=1)
    started = asked(tmp_path)[0]
    assert started[started.index("-n") + 1] == "0"          # never `all`: that would be gigabytes


def test_a_search_gets_longer_than_a_page(tmp_path):
    times = []

    class Timed(FakeCtx):
        async def run(self, argv, stdin=None, timeout=20, env=None):
            times.append(timeout)
            return await super().run(argv, stdin, timeout, env)

    for args in ({}, {"q": "rare"}):
        asyncio.run(journal.run(Timed(runs=[(["journalctl"], "")]), {"follow": False, **args}, _nothing))
    assert times[0] == 30 and times[1] >= 90                # 17 s for a rare word on girni, more when it is busy


async def _nothing(data):
    pass


def test_a_journalctl_that_dies_under_way_starts_again_behind_the_last_line(tmp_path, monkeypatch):
    fake(tmp_path, monkeypatch, ([["s=1", "one"]], 1, "Failed to iterate through journal: Bad message\n"),
         ([["s=2", "two"]], None, ""))
    got = follow(FakeCtx(), {"follow": True}, until=2)
    assert [r["msg"] for b in got for r in b["rows"]] == ["one", "two"]
    first, second = asked(tmp_path)
    assert "--after-cursor=s=1" in second and "--after-cursor=s=1" not in first
    assert second[second.index("-n") + 1] == "all"


def test_a_journalctl_that_only_dies_is_given_up_and_says_why(tmp_path, monkeypatch):
    fake(tmp_path, monkeypatch, ([], 1, "No journal files were opened due to insufficient permissions.\n"))
    with pytest.raises(VpcError) as error:
        follow(FakeCtx(), {"follow": True})
    assert error.value.code == "failed" and "insufficient permissions" in error.value.msg
    assert len(asked(tmp_path)) == 3


BROKEN = "Failed to iterate through journal: Bad message\n"


@pytest.mark.parametrize("found", ["", entry("kept", "s=3", 300) + "\n"])
def test_a_damaged_journal_says_so_and_keeps_what_was_read(found):
    got = []

    async def emit(data):
        got.append(data)
    ctx = FakeCtx("girni", runs=[(["journalctl"], 1, found, BROKEN)])
    asyncio.run(journal.run(ctx, {"follow": False, "q": "x"}, emit))
    [page] = got
    assert "could not be read" in page["rows"][0]["msg"] and "girni" in page["rows"][0]["msg"]
    assert page["rows"][0]["t"] == 0
    assert [r["msg"] for r in page["rows"][1:]] == (["kept"] if found else [])


@pytest.mark.parametrize("said", [
    "Data from the specified boot (-1) is not available: No such boot ID in journal\n",     # systemd 249
    "No journal boot entry found from the specified boot offset (-1).\n",                   # 255
    "No journal boot entry found for the specified boot (-1).\n"])                          # 257 and later
def test_a_boot_that_the_journal_no_longer_holds_is_said_in_words(said):
    ctx =FakeCtx("girni", runs=[(["journalctl"], 1, "", said)])
    with pytest.raises(VpcError) as error:
        asyncio.run(journal.run(ctx, {"follow": False, "boot": -1}, _nothing))
    assert error.value.code == "not_found"
    assert error.value.msg == "girni's journal holds nothing from before the last start."


@pytest.mark.parametrize("args", [{"q": "a\0b"}, {"q": "\ud800"}, {"boot": False}, {"boot": -1.0}])
def test_what_no_program_can_be_given_is_refused(args):
    with pytest.raises(VpcError) as error:
        asyncio.run(journal.run(FakeCtx(runs=[(["journalctl"], "")]), {"follow": False, **args}, _nothing))
    assert error.value.code == "bad_args"
