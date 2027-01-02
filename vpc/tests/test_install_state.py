"""state.json, kept.json, the one lock of all runs (contracts 28.2) and the file operations."""
import json
import os

import pytest

from installfakes import TOKEN
from vpc.install import fileops, state
from vpc.install.log import Log


def test_state_is_readable_for_the_window_and_keeps_what_was_there(tmp_path):
    state.write_state(tmp_path, kind="new", step=3, of=9, user="u")
    found = state.write_state(tmp_path, state="back")
    path = tmp_path / "var/lib/vpc-setup/state.json"
    assert path.stat().st_mode & 0o777 == 0o644
    assert found == state.read_state(tmp_path) and (found["kind"], found["step"], found["state"]) == ("new", 3, "back")
    assert state.kept(tmp_path) is None


def test_one_setup_at_a_time_and_nobody_else_can_hold_the_lock(tmp_path):
    with state.lock(tmp_path):
        assert (tmp_path / "run/vpc-setup.lock").stat().st_mode & 0o777 == 0o600
        with pytest.raises(state.Busy, match="Another setup is running"):
            with state.lock(tmp_path):
                pass
    with state.lock(tmp_path):
        pass


def test_the_log_takes_every_secret_out_and_is_not_for_others(tmp_path):
    log = Log(tmp_path / "setup.log")
    log.hide({"pin": "482913", "bot": {"token": TOKEN}})
    log.line(f"pin 482913 and {TOKEN}")
    assert "482913" not in log.text() and TOKEN not in log.text()
    assert (tmp_path / "setup.log").stat().st_mode & 0o777 == 0o640


def test_a_snapshot_puts_back_bytes_modes_links_and_trees(tmp_path):
    (tmp_path / "d/sub").mkdir(parents=True)
    (tmp_path / "d/sub/f").write_bytes(b"\x00\xff")
    os.chmod(tmp_path / "d/sub/f", 0o600)
    os.symlink("sub/f", tmp_path / "d/link")
    was = fileops.snapshot(tmp_path / "d", tree=True)
    fileops.gone(tmp_path / "d")
    (tmp_path / "d").write_text("a file now")
    fileops.restore(tmp_path / "d", json.loads(json.dumps(was)))
    assert (tmp_path / "d/sub/f").read_bytes() == b"\x00\xff"
    assert (tmp_path / "d/sub/f").stat().st_mode & 0o777 == 0o600 and os.readlink(tmp_path / "d/link") == "sub/f"
    fileops.restore(tmp_path / "d", {"kind": "none"})
    assert not (tmp_path / "d").exists()


def test_a_file_is_written_whole_or_not_at_all(tmp_path, monkeypatch):
    fileops.write(tmp_path / "f", b"one", 0o600)

    def breaks(*given):
        raise OSError("disk full")

    monkeypatch.setattr(os, "fsync", breaks)
    with pytest.raises(OSError):
        fileops.write(tmp_path / "f", b"two", 0o600)
    assert (tmp_path / "f").read_bytes() == b"one" and list(tmp_path.iterdir()) == [tmp_path / "f"]


def test_an_env_file_keeps_its_lines_and_only_gets_what_it_lacks(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# mine\nPROJECTS_ROOT=/x\nPCS=a\n")
    old = tmp_path / "old"
    old.write_text("TOKEN=1\nEMPTY=\nPCS=b\nPROJECTS_ROOT=/old\n")
    fileops.settings(path, 0o600, {"PC_NAME": "girni"}, {"PROJECTS_ROOT": "/y", "CLAUDE_CMD": "c"}, old,
                     drop=("PCS",), also={"ALLOWED_USER_IDS": "42"})
    lines = path.read_text().splitlines()
    assert lines[:3] == ["# mine", "PROJECTS_ROOT=/x", "PCS=a"]                 # what was there stays
    assert sorted(lines[3:]) == ["ALLOWED_USER_IDS=42", "CLAUDE_CMD=c", "EMPTY=", "PC_NAME=girni", "TOKEN=1"]
    with pytest.raises(ValueError, match="line break"):
        fileops.settings(path, 0o600, {"PC_NAME": "a\nTELEGRAM_BOT_TOKEN=b"}, {})


def test_a_json_file_gets_what_it_lacks_at_every_depth(tmp_path):
    path = tmp_path / "a.json"
    path.write_text('{"pc": "old", "front": {"addr": "1"}, "mine": 7}')
    fileops.settings(path, 0o600, {"pc": "new"}, {"pc": "x", "front": {"addr": "2", "key": "k"}, "acme": {}})
    assert json.loads(path.read_text()) == {"pc": "new", "front": {"addr": "1", "key": "k"}, "mine": 7, "acme": {}}
