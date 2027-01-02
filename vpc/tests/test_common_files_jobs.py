"""Search, sizes, copy and move: the processes behind their jobs, with both sets of search tools."""
import os
import shutil
import subprocess

import pytest

from vpc.common import files
from vpc.common.protocol import VpcError, unb64u

SYSTEM_TOOLS = ("find", "grep", "du")


def run(command, path=None):
    """What a job runner does: rows come out of parse(), the other lines are the progress text."""
    argv, parse = command
    env = dict(os.environ, PATH=path) if path else None
    done = subprocess.run(argv, capture_output=True, timeout=60, env=env)
    lines = done.stdout.decode().splitlines()
    return done.returncode, [r for r in map(parse, lines) if r], [line for line in lines if not parse(line)]


@pytest.fixture(params=["fd and rg", "find and grep"])
def tools(request, tmp_path_factory):
    wanted = SYSTEM_TOOLS if request.param == "find and grep" else SYSTEM_TOOLS + ("fd", "rg")
    folder = tmp_path_factory.mktemp("bin")
    for name in wanted:
        found = shutil.which(name) or (shutil.which("fdfind") if name == "fd" else None)     # Ubuntu's name for fd
        if not found:
            pytest.skip(f"{name} is not on this PC")
        os.symlink(found, folder / (os.path.basename(found) if name == "fd" else name))
    return str(folder)


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "root.cache"                       # the start folder may carry a pruned kind of name
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "Report.txt").write_text("one\nthe NEEDLE is here\nneedle again\n")
    (root / "sub" / ".hidden-report").write_text("nothing")
    for pruned in (".git", "node_modules", ".venv", "__pycache__", ".cache"):
        (root / pruned).mkdir()
        (root / pruned / "report-needle.txt").write_text("needle")
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "report-outside").write_text("needle")
    os.symlink(tmp_path / "outside", root / "sub" / "way-out")
    open(os.fsencode(root) + b"/report\nwith newline \xff", "w").write("needle\n")
    return root


def test_search_by_name(tools, tree):
    code, rows, _ = run(files.search_command(str(tree), "report"), tools)
    assert code == 0
    names = sorted(os.fsencode(os.path.relpath(r["path"], tree)) if "path_b" not in r else
                   os.path.relpath(unb64u(r["path_b"]), os.fsencode(tree)) for r in rows)
    assert names == [b"report\nwith newline \xff", b"sub/.hidden-report", b"sub/Report.txt"]
    assert {r["type"] for r in rows} == {"file"} and all(r["size"] >= 0 and r["mtime"] for r in rows)


def test_search_in_content(tools, tree):
    code, rows, _ = run(files.search_command(str(tree), "needle", content=True), tools)
    assert code == 0
    found = {(os.path.basename(r["path"]), r["line"]) for r in rows}
    assert found == {("Report.txt", 2), ("Report.txt", 3), ("report\nwith newline �", 1)}
    assert "the NEEDLE is here" in [r["text"] for r in rows]


def test_search_takes_the_words_as_they_are(tools, tree):
    (tree / "a[1]*.txt").write_text("-x (y.*)")
    (tree / "a1.txt").write_text("y")
    by_name = run(files.search_command(str(tree), "[1]*"), tools)[1]
    assert [os.path.basename(r["path"]) for r in by_name] == ["a[1]*.txt"]
    rows = run(files.search_command(str(tree), "-x (y.*)", content=True), tools)[1]
    assert [os.path.basename(r["path"]) for r in rows] == ["a[1]*.txt"]
    assert run(files.search_command(str(tree), "nothing-like-it"), tools)[:2] == (0, [])


def test_a_search_of_a_folder_that_is_gone_fails(tools, tmp_path):
    for command in (files.search_command(str(tmp_path / "gone"), "x"), files.du_command(str(tmp_path / "gone"))):
        code, rows, lines = run(command, tools)
        assert code == 1 and rows == [] and lines == ["It is not there any more. (gone)"]


def test_sizes(tree):
    code, rows, _ = run(files.du_command(str(tree)))
    sizes = {os.path.relpath(r["path"], tree): r["bytes"] for r in rows}
    assert code == 0 and sizes["."] > sizes["sub"] > 0


def test_copy_and_move(tree, tmp_path):
    (tmp_path / "dest").mkdir()
    os.chmod(tree / "sub" / "Report.txt", 0o751)
    os.utime(tree / "sub" / "Report.txt", (1, 1_000_000))
    code, rows, lines = run(files.copy_command([str(tree / "sub")], str(tmp_path / "dest")))
    copied = tmp_path / "dest" / "sub"
    assert (code, rows) == (0, []) and "1 of 1: sub" in lines[0]
    report = (copied / "Report.txt").stat()
    assert report.st_mode & 0o777 == 0o751 and report.st_mtime == 1_000_000
    assert os.readlink(copied / "way-out") == str(tmp_path / "outside")          # the link, not what it shows
    code, _, _ = run(files.copy_command([str(copied)], str(tree), move=True, overwrite=True))
    assert code == 0 and not copied.exists() and (tree / "sub" / "Report.txt").exists()


def test_names_that_no_line_can_hold_survive_a_copy(tree, tmp_path):
    (tmp_path / "dest").mkdir()
    odd = os.fsdecode(os.fsencode(tree) + b"/report\nwith newline \xff")
    code, _, lines = run(files.copy_command([odd], str(tmp_path / "dest")))
    assert code == 0 and os.listdir(os.fsencode(tmp_path / "dest")) == [b"report\nwith newline \xff"]
    assert len(lines) == 1                                                       # the newline did not break the line


def test_copy_refuses_before_it_changes_anything(tmp_path):
    for name in ("a", "b", "d", "d/dest"):
        (tmp_path / name).mkdir()
    (tmp_path / "a" / "f").write_text("new")
    (tmp_path / "b" / "f").write_text("other")
    (tmp_path / "dest").mkdir()
    (tmp_path / "dest" / "f").write_text("old")
    for items, dest in (([str(tmp_path / "a" / "f")], str(tmp_path / "dest")),       # there already
                        ([str(tmp_path / "d")], str(tmp_path / "d" / "dest")),       # into itself
                        ([str(tmp_path / "a" / "f")], str(tmp_path / "a"))):         # onto itself
        code, _, lines = run(files.copy_command(items, dest))
        assert code == 1 and lines, (items, dest)
    code, _, _ = run(files.copy_command([str(tmp_path / "a" / "f"), str(tmp_path / "b" / "f")],
                                        str(tmp_path / "d" / "dest")))
    assert code == 1 and os.listdir(tmp_path / "d" / "dest") == []                   # two of one name
    assert (tmp_path / "dest" / "f").read_text() == "old"
    assert run(files.copy_command([str(tmp_path / "a" / "f")], str(tmp_path / "dest"), overwrite=True))[0] == 0
    assert (tmp_path / "dest" / "f").read_text() == "new"
    with pytest.raises(VpcError):
        files.copy_command(["/"], str(tmp_path))


def test_why_a_job_failed_names_the_file(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "locked").touch(mode=0)
    (tmp_path / "dest").mkdir()
    code, _, lines = run(files.copy_command([str(tmp_path / "src")], str(tmp_path / "dest")))
    if os.geteuid():
        assert code == 1 and lines[-1] == "No permission. (locked)"
