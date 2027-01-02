"""Open point 25: a version that a save left beside a file is listed as what it is, and folder trees deeper than
Python's recursion are no trouble."""
import io
import os
import resource
import stat
import time
import zipfile

import pytest

from vpc.common import files
from vpc.common.files import single, transfer, tree
from vpc.common.protocol import VpcError

DEPTH = 1500


def test_a_version_a_save_left_is_listed_with_its_time_and_can_be_opened_or_deleted(tmp_path):
    day = time.localtime()
    at = time.mktime((day.tm_year, day.tm_mon, day.tm_mday, 14, 31, 0, 0, 0, -1))
    for name, when in ((".app.ts.1a2b3c4d.vpc-part", at), (".notes.md.0badcafe.vpc-part", at - 86400)):
        (tmp_path / name).write_text("old")
        os.utime(tmp_path / name, (when, when))
    (tmp_path / "app.ts").write_text("new")
    for quiet in (".big.bin.300000-1000.vpc-part", ".film.mp4.1a2b3c4d.vpc-copy", ".hidden"):
        (tmp_path / quiet).touch()                  # an upload that goes on, half a copy, a dot file
    found = {e["name"]: e for e in files.list(str(tmp_path))["entries"]}
    assert set(found) == {"app.ts", ".app.ts.1a2b3c4d.vpc-part", ".notes.md.0badcafe.vpc-part"}
    assert found[".app.ts.1a2b3c4d.vpc-part"]["kept"] == {"of": "app.ts", "title": "Your text of 14:31"}
    yesterday = time.strftime("%-d %b %H:%M", time.localtime(at - 86400))
    assert found[".notes.md.0badcafe.vpc-part"]["kept"]["title"] == f"Your text of {yesterday}"
    assert "kept" not in found["app.ts"]
    left = str(tmp_path / ".app.ts.1a2b3c4d.vpc-part")
    assert files.read(left)["text"] == "old"                                    # open
    files.delete([left])                                                        # or delete
    assert not os.path.exists(left)


def test_a_copy_writes_under_a_name_that_is_not_taken_for_a_left_text(tmp_path, monkeypatch):
    (tmp_path / "f").write_text("f")
    (tmp_path / "dest").mkdir()
    used, real = [], single.noreplace
    monkeypatch.setattr(single, "noreplace", lambda s, a, d, b: used.append(a) or real(s, a, d, b))
    transfer.run([str(tmp_path / "f")], str(tmp_path / "dest"), False, False, print)
    assert used[0].startswith(".f.") and used[0].endswith(".vpc-copy")


def descend(top) -> int:
    """The descriptor of the deepest folder of the chain d/d/d/... below `top`."""
    folder = os.open(top, os.O_RDONLY)
    for _ in range(DEPTH):
        inner = os.open("d", os.O_RDONLY, dir_fd=folder)
        os.close(folder)
        folder = inner
    return folder


def bottom(top) -> os.stat_result:
    folder = descend(top)
    try:
        return os.stat("f", dir_fd=folder)
    finally:
        os.close(folder)


@pytest.fixture
def deep(tmp_path):
    """A tree of 1,500 folders, with room for only 96 open descriptors."""
    folder = os.open(tmp_path, os.O_RDONLY)
    for name in ["deep"] + ["d"] * DEPTH:
        os.mkdir(name, dir_fd=folder)
        inner = os.open(name, os.O_RDONLY, dir_fd=folder)
        os.close(folder)
        folder = inner
    os.close(os.open("f", os.O_WRONLY | os.O_CREAT, 0o600, dir_fd=folder))
    os.close(folder)
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (96, hard))
    yield tmp_path / "deep"
    resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
    left = [str(p) for p in tmp_path.iterdir()]             # pytest's own clean-up would recurse
    files.delete(left, typed=next((os.path.basename(p) for p in left if os.path.isdir(p)), None))


def test_a_folder_mounted_inside_itself_ends_the_walk(tmp_path, monkeypatch):
    (tmp_path / "d" / "again").mkdir(parents=True)
    monkeypatch.setattr(tree, "identity", lambda fd: (1, 1))         # what a bind mount of an ancestor looks like
    with pytest.raises(VpcError, match="mounted inside itself"):
        files.delete([str(tmp_path / "d")], typed="d")
    assert (tmp_path / "d" / "again").exists()


def test_an_empty_folder_without_the_x_right_is_copied_and_deleted(tmp_path):
    (tmp_path / "d" / "shut").mkdir(parents=True)
    (tmp_path / "d" / "shut").chmod(0o600)                  # listed, but nothing in it can be reached
    (tmp_path / "dest").mkdir()
    transfer.run([str(tmp_path / "d")], str(tmp_path / "dest"), False, False, print)
    assert stat.S_IMODE((tmp_path / "dest" / "d" / "shut").stat().st_mode) == 0o600
    files.zip_to(io.BytesIO().write, [str(tmp_path / "d")])
    files.delete([str(tmp_path / "d"), str(tmp_path / "dest")], typed="d")
    assert os.listdir(tmp_path) == []


def test_a_deep_tree_is_given_rights_and_deleted(deep):
    files.chmod([str(deep)], "750", recursive=True, typed="deep")
    assert stat.S_IMODE(bottom(deep).st_mode) == 0o750
    assert files.delete([str(deep)], typed="deep") == {"done": DEPTH + 2} and not deep.exists()


def test_a_deep_tree_is_copied_merged_moved_and_zipped(deep):
    other = deep.parent / "other"
    other.mkdir()
    transfer.run([str(deep)], str(other), False, False, print)
    assert bottom(other / "deep").st_size == 0
    transfer.run([str(other / "deep")], str(deep.parent), True, True, print)        # into itself merged
    assert bottom(deep).st_size == 0 and not (other / "deep").exists()
    out = io.BytesIO()
    files.zip_to(out.write, [str(deep)])
    assert "deep/" + "d/" * DEPTH + "f" in zipfile.ZipFile(out).namelist()
