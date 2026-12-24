"""What vpc-root keeps: files that survive a full disk and a cut write, and a clock that does not go back."""

import errno
import os
import stat
import time

import pytest

from vpc.common.protocol import VpcError
from vpc.root import store as store_module
from vpc.root.clock import Clock
from vpc.root.store import Store, read, write
from vpc.tests.fixtures.rootparts import clock  # noqa: F401


def full_disk(monkeypatch):
    """Whatever needs new room fails; what stays inside the room that a file has works."""
    real = os.pwrite

    def pwrite(fd, data, at):
        room = os.fstat(fd).st_blocks * 512
        if at >= room:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(fd, bytes(data)[: room - at], at)

    monkeypatch.setattr(store_module.os, "pwrite", pwrite)


def test_a_file_is_replaced_whole_and_readable_only_by_its_owner(tmp_path):
    path = tmp_path / "x.json"
    write(path, b'{"a":1}')
    write(path, b'{"a":2}')
    assert read(path) == {"a": 2}
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert b'"a":1' not in b"".join(p.read_bytes() for p in tmp_path.iterdir())  # nothing old is left in the spare


def test_a_full_disk_still_takes_a_change(tmp_path, monkeypatch, clock):
    keep = Store(tmp_path / "s", clock)
    with keep.edit("state") as new:
        new["wrong"]["a"] = {"count": 1, "until": 0}
    full_disk(monkeypatch)
    with keep.edit("state") as new:
        new["wrong"]["a"] = {"count": 2, "until": 0}
    assert Store(tmp_path / "s", clock).state["wrong"]["a"]["count"] == 2


def test_what_does_not_fit_changes_nothing_unless_it_closes(tmp_path, monkeypatch, clock):
    keep = Store(tmp_path / "s", clock)
    with keep.edit("state") as new:
        new["code"] = "old"
    full_disk(monkeypatch)
    with pytest.raises(VpcError) as caught, keep.edit("state") as new:
        new["code"] = "x" * 100_000
    assert caught.value.code == "failed" and caught.value.extra["reason"] == "full"
    assert keep.state["code"] == "old"
    with pytest.raises(VpcError), keep.edit("state", closing=True) as new:
        new.update(off=True, code="x" * 100_000)
    assert keep.state["off"] is True  # taken away in memory all the same
    assert Store(tmp_path / "s", clock).state["code"] == "old"  # the file is the old one, whole


def test_a_cut_write_leaves_the_old_file(tmp_path, monkeypatch, clock):
    keep = Store(tmp_path / "s", clock)
    with keep.edit("state") as new:
        new["code"] = "old"
    real = os.pwrite
    monkeypatch.setattr(
        store_module.os,
        "pwrite",
        lambda fd, data, at: real(fd, bytes(data)[:5], at) if at == 0 else (_ for _ in ()).throw(KeyboardInterrupt),
    )
    with pytest.raises(KeyboardInterrupt), keep.edit("state") as new:
        new["code"] = "new"
    monkeypatch.undo()
    again = Store(tmp_path / "s", clock)
    assert again.state["code"] == "old" and not again.broken


@pytest.mark.parametrize("text", ["", "{", "[]", '{"off": 1}', '{"wrong": []}', '{"web": {"times": 5}}'])
def test_a_broken_state_closes_the_door_but_not_for_good(tmp_path, clock, text):
    folder = tmp_path / "s"
    folder.mkdir()
    (folder / "state.json").write_text(text)
    (folder / "state.json").chmod(0o600)
    keep = Store(folder, clock)
    assert keep.state["off"] and keep.state["pin_off"] and not keep.state["door"]
    with keep.edit("state") as new:  # what root at the PC does with `vpc on`
        new["off"] = False
    assert Store(folder, clock).state["off"] is False


def test_a_lost_state_closes_and_a_first_start_does_not(tmp_path, clock):
    keep = Store(tmp_path / "s", clock)
    assert not keep.state["off"] and keep.state["door"]
    with keep.edit("devices") as new:
        new["devices"]["a"] = {}
    assert Store(tmp_path / "s", clock).state["off"] is True  # devices without a state: it was there


def test_broken_devices_pair_nobody(tmp_path, clock):
    keep = Store(tmp_path / "s", clock)
    with keep.edit("devices") as new:
        new["devices"]["a"] = {"id": "a"}
    keep.path("devices").write_text('{"devices": {"a"')
    again = Store(tmp_path / "s", clock)
    assert again.devices["devices"] == {} and "devices" in again.broken


def test_a_file_that_others_can_write_is_not_believed(tmp_path, clock):
    keep = Store(tmp_path / "s", clock)
    with keep.edit("devices") as new:
        new["devices"]["a"] = {}
    keep.path("devices").chmod(0o666)
    assert Store(tmp_path / "s", clock).devices["devices"] == {}


def test_the_clock_never_goes_back(tmp_path, clock):
    clock.start(0)
    clock.set(1000)
    ahead = clock.now()
    clock.set(-500_000)
    assert clock.now() >= ahead
    assert clock.wall() < ahead - 400_000  # what is shown follows the time of day


def test_the_clock_starts_where_it_was_and_then_runs_on(tmp_path, clock):
    saved = clock.now() + 1000  # the PC's clock was set back while we were off
    clock.start(saved)
    assert clock.now() >= saved
    clock.set(60)
    assert 59 < clock.now() - saved < 62  # a wait goes on, it does not stand still


def test_old_dates_stay_old_when_the_clock_is_set_back(clock):
    clock.start(0)
    clock.set(100_000)
    now = clock.now()
    clock.set(0)
    assert clock.signed() >= now
    clock.trust()  # root at the PC says that this time is right
    assert abs(clock.signed() - clock.wall()) < 1


def test_a_time_server_may_put_the_clock_right():
    clock = Clock(synced=lambda: True)
    clock.start(clock.wall() + 20_000)  # the PC started five hours ahead
    assert abs(clock.signed() - clock.wall()) < 1
    assert clock.now() > clock.wall() + 10_000  # locks and limits do not follow


def test_setting_the_clock_forward_shortens_no_wait(monkeypatch):
    clock = Clock(synced=lambda: False)
    before, real = clock.now(), time.time
    monkeypatch.setattr(time, "time", lambda: real() + 86400)
    assert clock.now() - before < 5 and clock.wall() - before > 86000
    assert 890 < clock.to_wall(before + 900) - clock.wall() < 901  # and what is shown is the new time of day


def test_a_file_is_on_the_disk_before_it_takes_the_place_of_the_old_one(tmp_path, monkeypatch):
    path, seen = tmp_path / "x.json", []
    write(path, b"{}")
    real_sync, real_swap = os.fsync, store_module._swap
    monkeypatch.setattr(
        store_module.os, "fsync", lambda fd: seen.append(os.readlink(f"/proc/self/fd/{fd}")) or real_sync(fd)
    )
    monkeypatch.setattr(store_module, "_swap", lambda *given: seen.append("swap") or real_swap(*given))
    write(path, b'{"a":1}')
    assert seen[:3] == [str(tmp_path / ".x.json.spare"), "swap", str(tmp_path)]
