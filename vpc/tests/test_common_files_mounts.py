"""Something is mounted inside the folder that is deleted, given rights or moved. A folder of the same drive that is
mounted there (`mount --bind`, as in a chroot) has the same device number: what is deleted in it is gone in its real
place. The real mounts are made in a namespace of their own, which only the helper program sees."""
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from vpc.common import files
from vpc.common.files import transfer, tree
from vpc.common.protocol import VpcError

ROOT = str(Path(__file__).resolve().parents[2])
PRIVATE = ["unshare", "--map-root-user", "--mount", "--"]


def private() -> bool:
    try:
        return subprocess.run([*PRIVATE, "true"], capture_output=True, timeout=20).returncode == 0
    except OSError:
        return False


mounts = pytest.mark.skipif(not private(), reason="this PC lets no user make a namespace of his own")


def inside(code: str, top) -> list[str]:
    """What the code prints, run where mount() reaches nobody else."""
    head = (f"import os, subprocess, sys\nsys.path.insert(0, {ROOT!r})\nos.chdir(sys.argv[1])\ntop = sys.argv[1]\n"
            "from vpc.common import files\nfrom vpc.common.files import transfer\n"
            "from vpc.common.protocol import VpcError\n"
            "def mount(*args): subprocess.run(['mount', *args], check=True)\n"
            "def tried(call, *args, **kwargs):\n"
            "    try: call(*args, **kwargs); print('done')\n"
            "    except VpcError as error: print(error.code, error.msg)\n")
    done = subprocess.run([*PRIVATE, sys.executable, "-B", "-c", head + code, str(top)], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


@pytest.fixture
def full(tmp_path):
    """Many entries, and in the middle of them a folder to mount something on."""
    for number in range(20):
        (tmp_path / "d" / f"f{number}").mkdir(parents=True)
        (tmp_path / "d" / f"f{number}" / "x").write_text("x")
    (tmp_path / "d" / "f7" / "a name").mkdir()
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "photo").write_text("p")
    return tmp_path


def entries(top) -> int:
    return sum(len(folders) + len(names) for _, folders, names in os.walk(top))


@mounts
@pytest.mark.parametrize("how", ["'--bind', 'real'", "'-t', 'tmpfs', 'none'"], ids=["a folder", "a drive"])
def test_nothing_is_deleted_when_something_is_mounted_inside(full, how):
    before = entries(full / "d")
    said = inside(f"mount({how}, 'd/f7/a name')\ntried(files.delete, [f'{{top}}/d'], typed='d')", full)
    assert said == ["refused A drive is mounted inside; unmount it first."]
    assert entries(full / "d") == before and (full / "real" / "photo").exists()


@mounts
def test_a_folder_that_is_mounted_there_itself_is_not_emptied(full):
    said = inside("mount('--bind', 'real', 'd/f7/a name')\n"
                  "tried(files.delete, [f'{top}/d/f0', f'{top}/d/f7/a name'], typed='f0')", full)
    assert said[0].startswith("refused") and (full / "real" / "photo").exists()
    assert (full / "d" / "f0").exists()                     # checked before the first of them went


@mounts
def test_rights_reach_nothing_when_something_is_mounted_inside_but_a_drive_itself_can_have_them(full):
    (full / "real" / "photo").chmod(0o600)
    said = inside("mount('--bind', 'real', 'd/f7/a name')\ntried(files.chmod, [f'{top}/d'], '0755', True, 'd')\n"
                  "mount('-t', 'tmpfs', 'none', 'd/f1')\nopen('d/f1/on it', 'w').close()\n"
                  "tried(files.chmod, [f'{top}/d/f1'], '0711', True, 'f1')\n"
                  "print(oct(os.stat('d/f1/on it').st_mode & 0o777))", full)
    assert said == ["refused A drive is mounted inside; unmount it first.", "done", "0o711"]
    assert stat.S_IMODE((full / "real" / "photo").stat().st_mode) == 0o600


@mounts
def test_a_move_to_another_drive_does_not_empty_a_folder_that_is_mounted_inside(full):
    (full / "other").mkdir()
    said = inside("mount('--bind', 'real', 'd/f7/a name')\nmount('-t', 'tmpfs', 'none', 'other')\n"
                  "tried(transfer.run, [f'{top}/d'], f'{top}/other', True, False, lambda line: None)\n"
                  "print(os.listdir('other'))", full)
    assert said == ["refused A drive is mounted inside; unmount it first.", "[]"]
    assert (full / "real" / "photo").exists() and entries(full / "d") == 41


def table(tmp_path, monkeypatch, *points: str) -> None:
    """The list of mounts as the kernel writes it."""
    lines = [f"3{n} 24 259:2 /x {point} rw,relatime shared:1 - ext4 /dev/sda2 rw\n" for n, point in enumerate(points)]
    (tmp_path / "mountinfo").write_text("".join(lines))
    monkeypatch.setattr(tree, "MOUNTS", str(tmp_path / "mountinfo"))


def test_the_list_of_mounts_is_read_as_the_kernel_writes_it(full, monkeypatch):
    # without a namespace, so that every PC tries it: a space is written \040
    table(full, monkeypatch, "/", f"{full}/d/f7/a\\040name")
    with pytest.raises(VpcError, match="mounted inside"):
        files.delete([str(full / "d")], typed="d")
    assert entries(full / "d") == 41
    table(full, monkeypatch, "/", f"{full}/d2", f"{full}/real", str(full))      # beside it and above it
    files.delete([str(full / "d")], typed="d")
    assert not (full / "d").exists()


def test_a_link_to_a_folder_with_a_mount_can_go(full, monkeypatch):
    os.symlink(full / "d", full / "link")
    table(full, monkeypatch, "/", f"{full}/d/f7/a\\040name")
    files.delete([str(full / "link")])
    assert not (full / "link").is_symlink() and entries(full / "d") == 41


def test_a_move_on_one_drive_takes_a_mount_along(full, monkeypatch):
    table(full, monkeypatch, "/", f"{full}/d/f7/a\\040name")
    transfer.run([str(full / "d")], str(full / "real"), True, False, lambda line: None)
    assert entries(full / "real" / "d") == 41
