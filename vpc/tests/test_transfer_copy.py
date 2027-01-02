"""From one PC to the other (contracts 22.6): the files arrive whole, whatever happens on the way. Where they may not
go: test_transfer_copy_refused.py."""

import asyncio
import os
import sys
from pathlib import Path
from unittest.mock import Mock

from test_agent_core_world import eventually

import vpc.agent.transfercopy as copying
from vpc.root import ops

sys.path.insert(0, str(Path(__file__).with_name("data") / "transfer"))
from both import HOST, between  # noqa: E402
from line import Line  # noqa: E402

NAMES = ["film.mp4", "Ünï ☂ 'q' \"x\".bin", "-rf *.txt", "empty", ".hidden", "a%2Fb?x=1#y&z.txt"]


@between
async def test_files_arrive_whole_also_after_the_page_was_closed(p):
    made = p.make(**{name: size for name, size in zip(NAMES, (6_000_000, 1000, 17, 0, 5, 4 << 20))})
    p.line.slow = 0.005
    status, said = await p.hand_over(NAMES, copy="0123456789ab")
    assert (status, said) == (200, {"id": "0123456789ab"})
    await p.a.close()
    await p.b.close()
    row = await p.over("done")
    assert p.arrived() == made and not [name for name in os.listdir(p.there) if name.endswith("part")]
    here = [row[key] for key in ("id", "dir", "peer", "files", "files_done", "folder", "device")]
    assert here == [said["id"], "down", "girni", 6, 6, str(p.here), "Ajay's phone"]
    assert row["done"] == row["size"] == sum(map(len, made.values())) and int(row["over"], 16) == 0b111111
    row = p.row(p.g)  # and girni wrote down who, how many, and where to
    there = [row[key] for key in ("id", "dir", "peer", "files", "files_done", "folder", "state")]
    assert there == [said["id"], "up", "mercy", 6, 6, str(p.there), "done"] and row["done"] == row["size"]
    line = p.w.root.lines()[-1]["detail"]
    assert (line["act"], line["args"]["to"], line["args"]["files"]) == ("files.download", "girni", 6)
    for one in p.w.root.lines() + p.g.root.lines():
        assert ops.log(Mock(), **one)  # the real vpc-root takes each of these lines
    assert len(p.g.root.lines()) == 6 and {line["detail"]["act"] for line in p.g.root.lines()} == {"files.upload"}
    assert all(line.startswith(b"PUT /up/") and f"Host: {HOST}\r\n".encode() in line for line in p.line.heard)


@between
async def test_a_line_that_breaks_and_a_byte_that_turns_over(p):
    made = p.make(film=9_000_000)
    p.line.breaks = [None, 2_500_000, None, 1_000_000]  # each second request only asks how much is there
    assert (await p.hand_over(["film"]))[0] == 200
    row = await p.over("done", 30)
    assert p.arrived() == made and row["files_done"] == 1 and len(p.line.heard) == 6
    made = p.make(photo=300_000)
    p.line.breaks, p.line.spoil = [], [150_000]
    await p.hand_over(["photo"])
    await p.over("done")
    assert p.arrived()["photo"] == made["photo"]  # thrown away there, and sent once more


@between
async def test_an_answer_that_got_lost_does_not_start_a_second_copy(p):
    made = p.make(film=2_000_000, notes=10)
    up = [await p.address(name, len(data)) for name, data in made.items()]
    p.line.slow = 0.01
    for _ in range(3):  # the page asks again with the same number
        assert await p.hand_over(list(made), up=up, copy="a" * 12) == (200, {"id": "a" * 12})
    row = await p.over("done")
    assert row["files_done"] == 2 and p.arrived() == made
    assert len(p.w.app.transfers.book.rows) == 1
    status, said = await p.hand_over(list(made), up=up, copy="a" * 12)
    assert (status, said["code"]) == (400, "not_found")


@between
async def test_a_taken_name_and_a_file_that_is_gone_stop_only_themselves(p):
    made = p.make(taken=100, gone=100, good=100)
    up = [await p.address(name, 100) for name in made]
    (p.there / "taken").write_text("somebody was quicker")
    (p.here / "gone").unlink()
    (p.here / "gone").symlink_to("/etc/hostname")  # and never what a link leads to
    assert (await p.hand_over(list(made), up=up, size=300))[0] == 200
    row = await p.over("failed")
    assert sorted(row["left"]) == [[0, "exists"], [1, "gone"]]
    assert row["files_done"] == 1 and int(row["over"], 16) == 0b100
    assert p.arrived() == {"taken": b"somebody was quicker", "good": made["good"]}


@between
async def test_a_target_whose_disk_is_full(p):
    p.make(x=2_000_000)
    up = [await p.address("x", 2_000_000)]
    real = os.fstatvfs
    os.fstatvfs = lambda fd: type("Full", (), {"f_bavail": 0, "f_frsize": 4096})
    try:
        await p.hand_over(["x"], up=up)
        row = await p.over("failed")
    finally:
        os.fstatvfs = real
    assert row["left"] == [[0, "full"]] and row["code"] == "full" and not p.arrived()


@between
async def test_a_target_that_goes_away_and_comes_back_or_does_not(p):
    made = p.make(film=3_000_000)
    port = p.line.port
    p.line.breaks = [None, 1_000_000]
    await p.hand_over(["film"])
    await eventually(lambda: not p.line.breaks)
    await p.line.stop()
    await asyncio.sleep(0.5)
    assert p.row()["state"] == "running"
    p.w.later(300)
    p.line = await Line(p.cert, f"{p.g.dir}/agent.sock").start(port)
    await p.over("done")
    assert p.arrived() == made
    p.make(late=10)
    up = [await p.address("late", 10)]
    await p.line.stop()
    await p.hand_over(["late"], up=up)
    await asyncio.sleep(0.3)
    p.w.later(601)
    row = await p.over("failed")
    assert row["code"] == "away" and row["left"] == [[0, "away"]]


@between
async def test_a_file_that_changes_while_it_goes(p):
    p.make(log=3_000_000)
    p.line.breaks = [None, 1_000_000]
    p.line.slow = 0.01
    await p.hand_over(["log"])
    await eventually(lambda: not p.line.breaks)
    with open(p.here / "log", "ab") as file:
        file.write(b"one more line")
    assert (await p.over("failed"))["left"] == [[0, "changed"]] and not p.arrived()


@between
async def test_a_file_that_has_another_size_than_the_page_saw(p):
    """The other PC knows the size of the list. A shorter file would be asked for for ever, a longer one means nothing."""
    p.make(log=5000)
    for size in (9000, 3000):
        up = [await p.address("log", size)]
        await p.hand_over(["log"], up=up, size=size)
        assert (await p.over("failed"))["left"] == [[0, "changed"]]
    assert not list(p.there.iterdir())


@between
async def test_the_second_go_after_a_damaged_one_has_all_its_time(p):
    """What had arrived of the damaged one does not count: the ten minutes of "away" begin with each new byte."""
    made = p.make(film=24_000_000)
    p.line.slow = 0.001
    p.line.spoil, p.line.breaks = [None, 5_000_000], [None, None, 20_000_000]
    await p.hand_over(["film"])
    await eventually(lambda: len(p.line.heard) >= 3, 20)
    p.line.after = (4_000_000, lambda: p.w.later(700))
    await p.over("done", 40)
    assert p.arrived() == made


@between
async def test_many_files_are_handed_over_in_several_goes(p):
    made = p.make(**{f"f{n:03}": 500 + n for n in range(150)})
    names, size = list(made), sum(map(len, made.values()))
    for at in range(0, 150, 64):
        said = await p.hand_over(names[at : at + 64], of="150", at=str(at), size=size, copy="b" * 12)
        assert said == (200, {"id": "b" * 12})
    row = await p.over("done", 40)
    assert p.arrived() == made and row["files_done"] == 150 and int(row["over"], 16) == (1 << 150) - 1
    assert len(p.w.app.transfers.book.shown([])) == len(p.g.app.transfers.book.shown([])) == 1


@between
async def test_a_page_that_closes_before_all_are_handed_over(p):
    p.make(a=10, b=10)
    before, copying.IDLE = copying.IDLE, 0.3
    try:
        assert (await p.hand_over(["a", "b"], of="5"))[0] == 200
        row = await p.over("failed")
    finally:
        copying.IDLE = before
    assert row["code"] == "cut" and row["files_done"] == 2 and set(p.arrived()) == {"a", "b"}
