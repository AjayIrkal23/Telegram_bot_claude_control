"""A disk that takes nothing: what is in memory stays what is on it, nothing is unlocked that a restart would not lock
again, and a change does not pretend to be kept."""
import contextlib
import errno
import json
import os
import stat
from pathlib import Path

import pytest
from test_agent_core_changes import area, begin, change_test, fake, state  # noqa: F401  (area: the fixture)
from test_agent_core_relock import desk_test

from vpc.agent import config


def _full(path, data):
    raise OSError(errno.ENOSPC, "No space left on device")


@contextlib.contextmanager
def full_disk():
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(config, "write_json", _full)
        yield


def test_what_could_not_be_written_is_not_remembered(tmp_path):
    saved = config.Saved(str(tmp_path / "x.json"))
    saved["a"] = 1
    with full_disk():
        for change in (lambda: saved.__setitem__("a", 2), lambda: saved.__setitem__("b", 1), lambda: saved.pop("a"),
                       lambda: saved.__delitem__("a"), lambda: saved.update(b=2),
                       lambda: saved.setdefault("b", 1), saved.clear):
            with pytest.raises(OSError):
                change()
            assert saved == {"a": 1}
    saved["b"] = 2
    assert config.Saved(saved.path) == {"a": 1, "b": 2}


def test_what_was_written_stays_after_a_power_cut_right_after(tmp_path, monkeypatch):
    """The file and its name go to the disk: else the folder of a terminal of a moment ago is gone after the start."""
    synced, real = [], os.fsync

    def fsync(fd):
        synced.append(stat.S_ISDIR(os.fstat(fd).st_mode))
        real(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    config.write_json(tmp_path / "terms.json", {"recent": []})
    assert synced == [False, True]


@desk_test
async def test_nothing_is_unlocked_that_could_not_be_noted(w, desk):
    b = await w.browser(unlocked=True)
    with full_disk():
        answer = await b.signed("power.unlock")
    assert answer["code"] == "failed" and "disk" in answer["msg"] and desk.calls == []
    assert (await b.signed("power.unlock"))["ok"]                       # with room again
    assert json.loads(Path(w.dir, "agent-state.json").read_text())["open"] == ["power.unlock"]
    with full_disk():
        assert (await b.req("power.lock"))["ok"] and desk.locked        # locking never waits for the disk


async def _pending(w):
    b = await w.browser(unlocked=True)
    number = await begin(b)
    w.later(1)
    await b.until(state("pending"))
    return b, number


@change_test
async def test_keep_says_that_a_restart_takes_it_back(w):
    b, number = await _pending(w)
    with full_disk():
        answer = await b.req("change.keep", id=number)
    assert answer["code"] == "failed" and "restart" in answer["msg"] and fake.kept == ["1.5"]
    assert (await b.until(state("kept")))["change"]["msg"] == answer["msg"]
    assert w.root.lines()[-1]["ev"] == "change_kept"


@change_test
async def test_a_way_back_is_logged(w):
    b, number = await _pending(w)
    with full_disk():
        assert (await b.req("change.undo", id=number))["ok"]
    assert fake.value["scale"] == 1.0 and w.root.lines()[-1]["ev"] == "change_reverted"
    assert not w.app.changes.busy()
