"""What vpc-root keeps and puts back: a spare that somebody else has a hand on, the way back of a file, what it says
when that fails, and what the agent hears when a device is taken off."""

import base64
import errno
import os
from types import SimpleNamespace

import pytest

from vpc.root import store, undo
from vpc.root.runner import Runner
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401


def put_back(tmp_path, path, data: bytes, mode: int = 0o644) -> None:
    runner = Runner(SimpleNamespace(record=False, fixtures=None, state_dir=tmp_path))
    runner.restore(str(path), base64.b64encode(data).decode(), mode)


def test_a_spare_with_a_second_name_is_made_anew(tmp_path):
    """pin.json that another user has copied in, say: it must not stop every later write."""
    path = tmp_path / "pin.json"
    store.write(path, b'{"a": 1}')
    spare = tmp_path / ".pin.json.spare"
    other = tmp_path / "somewhere"
    os.link(spare, other)
    store.write(path, b'{"a": 2}')
    assert store.read(path) == {"a": 2}
    assert spare.stat().st_nlink == 1 and other.stat().st_nlink == 1  # the other one was not written into


def test_two_who_put_the_same_file_back_do_not_take_it_from_each_other(tmp_path, monkeypatch):
    """vpc-root and undo.py are two processes."""
    path = tmp_path / "hosts"
    path.write_bytes(b"now")
    real = os.replace

    def between(source, target):
        monkeypatch.setattr(os, "replace", real)
        put_back(tmp_path, path, b"the other one")
        real(source, target)

    monkeypatch.setattr(os, "replace", between)
    put_back(tmp_path, path, b"mine")
    assert path.read_bytes() == b"mine" and [one.name for one in tmp_path.iterdir()] == ["hosts"]


def test_on_a_full_disk_what_is_as_it_was_is_no_fault_and_nothing_is_left(tmp_path, monkeypatch):
    path = tmp_path / "hosts"
    path.write_bytes(b"as before")
    path.chmod(0o644)

    def full(fd):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "fsync", full)
    put_back(tmp_path, path, b"as before")
    with pytest.raises(OSError):
        put_back(tmp_path, path, b"something else")
    assert path.read_bytes() == b"as before" and [one.name for one in tmp_path.iterdir()] == ["hosts"]


def test_the_same_text_with_other_rights_is_put_back(tmp_path):
    path = tmp_path / "hosts"
    path.write_bytes(b"as before")
    path.chmod(0o600)
    put_back(tmp_path, path, b"as before", 0o644)
    assert path.stat().st_mode & 0o777 == 0o644


def test_it_says_why_a_step_did_not_work_and_not_the_hint(monkeypatch):
    monkeypatch.setattr(undo, "PAUSE", 0)
    said = "Error: Connection activation failed.\nHint: use 'journalctl -xe NM_CONNECTION=1' to get more details.\n"
    assert undo._step(lambda argv, timeout: (4, "", said), ["nmcli"]) == "Connection activation failed."
    assert undo._step(lambda argv, timeout: (4, "one\ntwo\n", ""), ["nmcli"]) == "two"
    assert undo._step(lambda argv, timeout: (4, "", ""), ["nmcli"]) == "nmcli ended with 4"


@pytest.mark.parametrize("others, line", [(1, "1 more is waiting."), (2, "2 more are waiting.")])
@scenario
async def test_how_many_browsers_are_waiting(lab, others, line):
    async with lab() as it:
        question = {"req": "r1", "browser": "Chrome on Windows", "same": True, "others": others}
        it.core.notices.asked({**question, "origin": it.settings["origins"][0]})
        await it.settle(lambda: it.telegram.texts())
        assert it.telegram.texts()[-1].endswith(line)


@scenario
async def test_a_device_that_is_taken_off_is_told_also_when_it_has_no_session(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.op("end", sid=phone.sid)
        await it.admin("remove", root=False, device=phone.device)
        assert {"event": "revoked", "device": phone.device} in it.events
