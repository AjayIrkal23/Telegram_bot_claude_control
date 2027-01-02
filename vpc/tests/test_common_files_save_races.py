"""Somebody else writes while we save (contracts 23.1): nothing that is not ours or what we read may be lost."""
import errno
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from vpc.common import files
from vpc.common.files import change
from vpc.common.protocol import VpcError

ROOT = str(Path(__file__).resolve().parents[2])


def put(path, text: str) -> None:
    """As Claude writes: a new file beside, renamed over the old one."""
    beside = path.with_name("beside")
    beside.write_text(text)
    os.replace(beside, path)


@pytest.fixture
def target(tmp_path):
    (tmp_path / "f").write_text("old\n")
    return tmp_path / "f"


def save(target) -> None:
    change.write(str(target), "mine\n", hashlib.sha256(b"old\n").hexdigest())


def during_fsync(monkeypatch, act) -> None:
    """`act` happens once, after the comparison and before our text takes the name."""
    real, done = os.fsync, []

    def sync(fd):
        real(fd)
        if not done:
            done.append(1)
            act()

    monkeypatch.setattr(os, "fsync", sync)


def refused_as_changed(target) -> None:
    with pytest.raises(VpcError) as caught:
        save(target)
    assert caught.value.code == "busy" and caught.value.msg == "It changed on the PC since you opened it."


def others(target) -> dict:
    return {p.name: p for p in target.parent.iterdir() if p != target}


@pytest.mark.parametrize("how", [put, lambda path, text: path.write_text(text)], ids=["renamed over", "in place"])
def test_what_is_written_during_the_save_stays(target, monkeypatch, how):
    during_fsync(monkeypatch, lambda: how(target, "theirs\n"))
    refused_as_changed(target)
    assert target.read_text() == "theirs\n" and others(target) == {}


def test_a_write_into_the_file_it_had_open_is_seen_after_the_names_have_traded(target, monkeypatch):
    real, trades = change.exchange, []
    with open(target, "r+") as theirs:                  # opened before the save, cut and written after the trade

        def trade(*args):
            real(*args)
            if not trades:
                theirs.truncate()
                theirs.write("theirs\n")
                theirs.flush()
            trades.append(1)

        monkeypatch.setattr(change, "exchange", trade)
        refused_as_changed(target)
    assert target.read_text() == "theirs\n" and others(target) == {} and len(trades) == 2


def test_a_link_that_appears_in_the_middle_stays_a_link_and_is_not_followed(target, monkeypatch):
    secret = target.with_name("secret")
    secret.write_text("secret\n")

    def link():
        target.unlink()
        target.symlink_to(secret)

    during_fsync(monkeypatch, link)
    refused_as_changed(target)
    assert target.is_symlink() and secret.read_text() == "secret\n" and list(others(target)) == ["secret"]


def test_a_folder_that_appears_in_the_middle_stays(target, monkeypatch):
    def folder():
        target.unlink()
        target.mkdir()

    during_fsync(monkeypatch, folder)
    refused_as_changed(target)
    assert target.is_dir() and others(target) == {}


def test_a_file_that_is_removed_in_the_middle_is_not_made_again(target, monkeypatch):
    during_fsync(monkeypatch, target.unlink)
    refused_as_changed(target)
    assert not target.exists() and others(target) == {}


@pytest.mark.parametrize("how", [put, lambda path, text: path.write_text(text)], ids=["renamed over", "in place"])
def test_a_third_version_while_we_give_the_second_back(target, monkeypatch, how):
    during_fsync(monkeypatch, lambda: put(target, "second\n"))
    real, trades = change.exchange, []

    def trade(*args):
        trades.append(1)
        if len(trades) == 2:            # "second" came out and is about to go back under the name
            how(target, "third\n")
        real(*args)

    monkeypatch.setattr(change, "exchange", trade)
    refused_as_changed(target)
    assert target.read_text() == "third\n"                                  # the newest one is the file
    assert [p.read_text() for p in others(target).values()] == ["second\n"]          # the other one is kept
    listed = files.list(str(target.parent))["entries"]                      # and the Files tab says what it is
    assert [e["kept"]["of"] for e in listed if "kept" in e] == ["f"]


def test_a_name_removed_while_we_give_back_gets_their_text_again(target, monkeypatch):
    during_fsync(monkeypatch, lambda: put(target, "theirs\n"))
    real, trades = change.exchange, []

    def trade(*args):
        trades.append(1)
        if len(trades) == 2:
            target.unlink()
        real(*args)

    monkeypatch.setattr(change, "exchange", trade)
    refused_as_changed(target)
    assert target.read_text() == "theirs\n" and others(target) == {}


def test_an_error_after_the_names_have_traded_removes_nothing(target, monkeypatch):
    during_fsync(monkeypatch, lambda: put(target, "theirs\n"))

    def broken(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(change, "_seen", broken)
    with pytest.raises(KeyboardInterrupt):
        save(target)
    assert "theirs\n" in [p.read_text() for p in target.parent.iterdir()]


@pytest.mark.parametrize("number", [errno.EINVAL, errno.ENOSYS])
def test_a_disk_that_cannot_trade_names_looks_once_more(target, monkeypatch, number):
    def cannot(*args):
        raise OSError(number, os.strerror(number))

    monkeypatch.setattr(change, "exchange", cannot)
    during_fsync(monkeypatch, lambda: put(target, "theirs\n"))
    refused_as_changed(target)
    assert target.read_text() == "theirs\n" and others(target) == {}
    target.write_text("old\n")
    save(target)
    assert target.read_text() == "mine\n" and others(target) == {}


def program(code: str, *args: str) -> subprocess.Popen:
    head = f"import sys; sys.path.insert(0, {ROOT!r})\n"
    # a file, not a pipe: on a PC with many pipes a new one holds 8 KB, and nobody reads it while we go on saving
    said = tempfile.TemporaryFile("w+")
    child = subprocess.Popen([sys.executable, "-c", head + code, *args], stdout=said, text=True)
    child.said = said
    return child


def words(child: subprocess.Popen, timeout: float) -> list[str]:
    child.wait(timeout=timeout)
    child.said.seek(0)
    return child.said.read().split()


def test_two_savers_of_ours_2000_times_lose_no_line(tmp_path):
    code = """
import hashlib
from vpc.common import files
from vpc.common.protocol import VpcError
path, who = sys.argv[1], sys.argv[2]
for n in range(2000):
    old = open(path, "rb").read()
    try:
        files.write(path, old.decode() + f"{who}{n}\\n", hashlib.sha256(old).hexdigest())
        print(f"{who}{n}")
    except VpcError as error:
        assert error.code == "busy", error.code
"""
    path = tmp_path / "f"
    path.write_text("")
    both = [program(code, str(path), who) for who in "ab"]
    saved = [words(child, 120) for child in both]
    assert [child.returncode for child in both] == [0, 0] and all(saved)
    have = path.read_text().split()
    assert sorted(have) == sorted(saved[0] + saved[1])          # every "saved" is in the file, once
    assert len(saved[0]) + len(saved[1]) < 4000                 # they did get in each other's way
    assert os.listdir(tmp_path) == ["f"]


def test_against_another_program_that_writes_2000_times_no_text_is_destroyed(tmp_path):
    # the other program trades names too, so that it can tell every version it displaced: nothing is destroyed by it
    code = """
import os, random, time
from vpc.common.files.paths import exchange
folder = os.open(sys.argv[1], os.O_RDONLY)
mine = os.path.join(sys.argv[1], "theirs")
for n in range(2000):
    with open(mine, "x") as file:
        file.write(f"b{n}\\n")
    exchange(folder, "theirs", "f")
    print(open(mine).read().strip())
    os.unlink(mine)
    time.sleep(random.random() / 3000)
"""
    path = tmp_path / "f"
    path.write_text("start\n")
    other = program(code, str(tmp_path))
    saved, replaced, busy, n = set(), set(), 0, 0
    while other.poll() is None or n < 2000:
        old = path.read_bytes()
        try:
            change.write(str(path), f"a{n}\n", hashlib.sha256(old).hexdigest())
            saved.add(f"a{n}")
            replaced.add(old.decode().strip())
        except VpcError as error:
            assert error.code == "busy"
            busy += 1
        n += 1
    displaced = set(words(other, 60))
    kept = {p.read_text().strip() for p in tmp_path.iterdir() if p.name != "theirs"}
    accounted = displaced | replaced | kept
    assert other.returncode == 0 and saved and busy                     # both got through, and they did collide
    assert {f"b{i}" for i in range(2000)} - accounted == set()
    assert saved - accounted == set()
