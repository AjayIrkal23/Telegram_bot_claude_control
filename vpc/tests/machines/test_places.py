"""The places, the memory and the processors, with made-up figures; what starts a QEMU is only looked at, never run."""
import asyncio
import json
from pathlib import Path

import pytest

from vpc.tests.machines import image, places, qemu
from vpc.tests.machines.places import GB, Figures, Places

ROOMY = Figures(group=20 * GB, pc=60 * GB, pressure=1.0)


class Time:
    """A clock that a wait moves."""

    def __init__(self):
        self.now, self.waits = 0.0, []

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds


def taker(tmp_path: Path, figures, time: Time, said=None) -> Places:
    told = iter(figures) if isinstance(figures, list) else None
    last = [figures[-1] if told else figures]
    return Places(tmp_path, lambda: next(told, last[0]) if told else last[0], time.sleep, time,
                  (said.append if said is not None else lambda _: None))


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 10))


def test_four_places_and_no_fifth(tmp_path):
    time, said = Time(), []
    places_ = taker(tmp_path, ROOMY, time, said)

    async def all_four_then_one():
        held = [(await places_.take())[0] for _ in range(4)]
        fifth = asyncio.ensure_future(places_.take())
        for _ in range(3):
            await asyncio.sleep(0)
        assert not fifth.done() and any("four places" in line for line in said)
        held[1].release()
        got = await fifth
        assert [p.path.name for p in got] == ["place2"]
        for place in [*held, *got]:
            place.release()
    time.sleep = lambda seconds: asyncio.sleep(0)           # the wait is only let pass
    places_.sleep = time.sleep
    run(all_four_then_one())


def test_two_places_are_taken_in_one_step_or_not_at_all(tmp_path):
    time = Time()
    places_ = taker(tmp_path, ROOMY, time)

    async def check():
        held = [(await places_.take())[0] for _ in range(3)]
        assert places_._grab(2) == []                        # one is free: a case of two takes none of it
        last = places_._grab(1)
        assert [p.path.name for p in last] == ["place4"]
        for place in [*held, *last]:
            place.release()
        both = await places_.take(2)
        assert len(both) == 2
        for place in both:
            place.release()
    run(check())
    with pytest.raises(ValueError):
        run(places_.take(5))


@pytest.mark.parametrize("figures, why", [
    (Figures(7 * GB, 60 * GB, 0), "group"), (Figures(20 * GB, 23 * GB, 0), "PC"),
    (Figures(8 * GB, 24 * GB, 0), None)])
def test_a_start_needs_8_GB_of_the_group_and_24_of_the_pc(figures, why):
    found = places.short(figures)
    assert (found is None) if why is None else why in found


def test_two_machines_need_more(tmp_path):
    assert places.short(Figures(11 * GB, 60 * GB, 0), 2) and places.short(Figures(12 * GB, 28 * GB, 0), 2) is None


def test_memory_is_waited_for_as_long_as_it_takes(tmp_path):
    time = Time()
    tight = Figures(4 * GB, 60 * GB, 0)
    got = run(taker(tmp_path, [tight] * 100 + [ROOMY], time).take())
    assert len(time.waits) == 100 and time.now == 1000 and got
    got[0].release()


def test_busy_processors_hold_a_start_back_for_at_most_ten_minutes(tmp_path):
    time = Time()
    busy = Figures(20 * GB, 60 * GB, 90.0)
    got = run(taker(tmp_path, busy, time).take())
    assert time.now == places.PRESSURE_WAIT and got           # it starts all the same, after 10 minutes
    got[0].release()
    calm = Time()
    got = run(taker(tmp_path, [busy, busy, ROOMY], calm).take())
    assert calm.now == 20 and got                             # as soon as it is calm
    got[0].release()


def test_a_machine_is_stopped_below_3_GB_of_the_group_or_12_of_the_pc():
    assert not places.starved(Figures(3 * GB, 12 * GB, 99))
    assert places.starved(Figures(3 * GB - 1, 60 * GB, 0)) and places.starved(Figures(20 * GB, 12 * GB - 1, 0))


def test_only_the_youngest_machine_gives_way(tmp_path):
    places_ = taker(tmp_path, ROOMY, Time())
    first, second = run(places_.take())[0], run(places_.take())[0]
    second.since = first.since + 5
    (tmp_path / second.path.name).write_text(json.dumps({"since": second.since}))
    assert second.youngest() and not first.youngest()
    second.release()
    assert first.youngest()                                   # a place that nobody holds does not count
    first.release()


def test_the_group_counts_without_the_file_cache(tmp_path):
    group = tmp_path / "app.slice/commands/scope"
    group.mkdir(parents=True)
    (group / "memory.max").write_text("max\n")
    commands = group.parent
    (commands / "memory.max").write_text(str(42 * GB))
    (commands / "memory.stat").write_text(f"anon {6 * GB}\nfile {30 * GB}\nshmem {GB}\n")
    assert places.group_free(group, tmp_path) == 35 * GB      # the 30 GB of file cache do not count
    assert places.group_free(tmp_path / "elsewhere", tmp_path) is None


def test_the_figures_of_this_pc_are_read():
    now = places.read_figures()
    assert 0 < now.pc < 4096 * GB and now.group > 0 and 0 <= now.pressure <= 100


def command(internet: bool) -> list[str]:
    spec = {"cpus": 4, "memory": 4096, "monitors": 2}
    return qemu.argv(Path("/tmp/m"), Path("/tmp/m/disk.qcow2"), spec, 2222, [("10.0.2.100", 8443)], internet)


def test_a_machine_dies_with_its_runner_and_reaches_nothing_but_the_stand_ins():
    words = command(internet=False)
    assert words[:3] == ["/usr/bin/setpriv", "--pdeathsig", "KILL"] and words[3:8] == [
        "/usr/bin/nice", "-n", "15", "/usr/bin/ionice", "-c"]
    net = words[words.index("-netdev") + 1]
    assert net.startswith("user,id=n0,hostfwd=tcp:127.0.0.1:2222-:22,restrict=on,")
    assert "guestfwd=tcp:10.0.2.100:443-cmd:" in net and net.endswith("STDIO TCP:127.0.0.1:8443")
    assert "restrict=on" not in command(internet=True)[command(internet=True).index("-netdev") + 1]
    assert not any(word.startswith(("tap", "bridge")) for word in words)


def test_an_image_is_taken_only_with_the_sum_that_ubuntu_names(tmp_path):
    body = b"an image"
    import hashlib
    named = hashlib.sha256(body).hexdigest()

    def get(url: str, to: Path) -> None:
        if url.endswith("SHA256SUMS"):
            to.write_text(f"{'0' * 64} *jammy-server-cloudimg-amd64.tar.gz\n{sums} *jammy-server-cloudimg-amd64.img\n")
        else:
            to.write_bytes(body)
    sums = "1" * 64
    with pytest.raises(RuntimeError, match="does not have the sum"):
        image.fetch("jammy", tmp_path, get)
    assert not list((tmp_path / "base").glob("*.img"))
    sums = named
    assert image.fetch("jammy", tmp_path, get).read_bytes() == body


def test_a_picture_of_qemu_becomes_a_png(tmp_path):
    (tmp_path / "s.ppm").write_bytes(b"P6\n2 2\n255\n" + bytes(range(12)))
    made = qemu.png(tmp_path / "s.ppm", tmp_path / "s.png").read_bytes()
    assert made[:8] == b"\x89PNG\r\n\x1a\n" and made[16:24] == (2).to_bytes(4, "big") * 2
    import zlib
    data = made[made.index(b"IDAT") + 4:made.index(b"IEND") - 8]
    assert zlib.decompress(data) == b"\0" + bytes(range(6)) + b"\0" + bytes(range(6, 12))
