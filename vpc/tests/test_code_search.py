"""code.names and code.search (contracts 23.2)."""
import asyncio
import os
import re
import time

import pytest
from test_agent_core_world import eventually
from test_code_world import Repo, do, refused, scenario, search

from vpc.agent.code.search import hits, pattern, wanted


async def names(w, root) -> list[str]:
    found = await do(w, "code.names", root=str(root))
    assert set(found) == {"names", "more"} and found["more"] is False
    return found["names"]


@scenario
async def test_the_files_of_a_repository_and_of_a_plain_folder(w, tmp_path):
    repo = Repo(tmp_path / "p", w.home)
    for name in ("src/a.ts", "src/größe 😀.ts", ".hidden", "a.log", "node_modules/x.js", "gone.py", "dist/kept.js"):
        repo.write(name, "x")
    repo.write(".gitignore", "*.log\nnode_modules/\n")
    repo.git("add", "-A")
    repo.write("new.ts", "x")
    (repo.root / "gone.py").unlink()
    with open(os.path.join(os.fsencode(repo.root), b"caf\xe9.ts"), "w") as file:
        file.write("x")
    inner = Repo(repo.root / "inner", w.home)
    inner.write("deep/b.ts", "x")
    assert sorted(await names(w, repo.root)) == sorted([".gitignore", ".hidden", "dist/kept.js", "inner/deep/b.ts", "new.ts", "src/a.ts",
                                                        "src/größe 😀.ts"])
    plain = tmp_path / "plain"
    for name in ("b/a.txt", "a.txt", ".env", "node_modules/x.js", "dist/x.js", "__pycache__/x.pyc"):
        (plain / name).parent.mkdir(parents=True, exist_ok=True)
        (plain / name).write_text("x")
    (plain / "round").symlink_to(plain)
    assert await names(w, plain) == [".env", "a.txt", "b/a.txt"]
    assert await refused(w, "code.names", root=str(tmp_path / "no")) == ("not_found", "gone")


@scenario
async def test_more_names_than_he_can_read(w, tmp_path):
    w.patch.setattr("vpc.agent.code.names.MOST", 5)
    for i in range(6):
        (tmp_path / f"{i}.txt").touch()
    found = await do(w, "code.names", root=str(tmp_path))
    assert len(found["names"]) == 5 and found["more"] is True


@scenario
async def test_rows_as_the_page_counts(w, tmp_path):
    repo = Repo(tmp_path / "p", w.home)
    repo.write("a.ts", "one\r\nlet größe = '😀 found'; // found\r\nfound\r\n")
    repo.write("b.bin", "found\0")
    (repo.root / "latin.txt").write_bytes("größe found".encode("latin-1"))
    repo.write("a.log", "found")
    repo.write(".gitignore", "*.log")
    (repo.root / "link.ts").symlink_to("a.ts")
    job = await search(w, repo.root, "found")
    assert job["state"] == "done" and job["kind"] == "code.search"
    line = "let größe = '😀 found'; // found"
    assert job["rows"] == [{"path": "a.ts", "line": 2, "col": 16, "len": 5, "text": line},
                           {"path": "a.ts", "line": 3, "col": 0, "len": 5, "text": "found"}]
    assert line.encode("utf-16-le")[2 * 16:2 * 21].decode("utf-16-le") == "found"
    assert job["line"] == "2 files searched"
    assert (await search(w, repo.root, "nowhere"))["rows"] == []


@scenario
async def test_the_mark_at_the_beginning_is_not_counted(w, tmp_path):
    """The page takes it off before it counts places."""
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "a.ts").write_bytes("\ufeffimport a;\r\nimport b;\r\n".encode())
    rows = (await search(w, tmp_path / "p", "^import", regex=True))["rows"]
    assert [(row["line"], row["col"], row["text"]) for row in rows] == [(1, 0, "import a;"), (2, 0, "import b;")]


@scenario
async def test_what_he_types_is_text(w, tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "a.sh").write_text("run -e --version\nrun -E --VERSION\na.b\naxb\nabc_def abc\n")

    async def lines(q, **more):
        return [row["line"] for row in (await search(w, tmp_path / "p", q, **more))["rows"]]
    assert await lines("-e --version") == [1]
    assert await lines("-e --version", case=False) == [1, 2]
    assert await lines("a.b") == [3] and await lines("a.b", regex=True) == [3, 4]
    assert await lines("abc", word=True) == [5] and (await search(w, tmp_path / "p", "abc", word=True))["rows"][0]["col"] == 8
    assert await lines("^run.*version$", regex=True) == [1]
    assert await lines("x*", regex=True) == [4]             # nothing at all is no place
    for wrong in ("(", "a{2,1}", "(?P<x>a)(?P<x>b)"):
        answer = await w.b.req("code.search", root=str(tmp_path / "p"), q=wrong, case=True, word=False, regex=True, only=[])
        with pytest.raises(re.error) as python:
            re.compile(wrong)
        assert answer["code"] == "bad_args" and str(python.value) in answer["msg"]
    assert (await refused(w, "code.search", root=str(tmp_path / "p"), q="", case=True, word=False, regex=False, only=[]))[0] == "bad_args"
    two = await w.b.req("code.search", root=str(tmp_path / "p"), q="a\nb", case=True, word=False, regex=False, only=[])
    assert (two["code"], two["msg"]) == ("bad_args", "The search takes one line.")
    assert await refused(w, "code.search", root="/nowhere", q="a", case=True, word=False, regex=False, only=[]) == ("not_found", "gone")


@scenario
async def test_an_expression_that_never_ends_is_ended(w, tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "a.txt").write_text("found first\n" + "a" * 40 + "b\n")
    began = time.monotonic()
    args = {"root": str(tmp_path / "p"), "case": True, "word": False, "regex": True, "only": []}
    first, second = [(await do(w, "code.search", q=q, **args))["job"] for q in ("(a+)+$", "(a|a)+$")]
    await asyncio.sleep(1)
    jobs = w.app.jobs.all
    assert jobs[first]["state"] == jobs[second]["state"] == "running"
    # the agent is not held up by it, and he can stop it
    assert time.monotonic() - began < 5 and (await w.b.req("job.cancel", id=second))["ok"]
    await eventually(lambda: jobs[second]["state"] == "cancelled", 5)
    await eventually(lambda: jobs[first]["state"] != "running", 30)
    assert jobs[first]["state"] == "done" and jobs[first]["line"] == "Stopped after 20 seconds"
    assert 18 < time.monotonic() - began < 26


@scenario
async def test_a_thousand_rows_and_the_word_for_it(w, tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "a.txt").write_text("found\n" * 5000)
    job = await search(w, tmp_path / "p", "found")
    assert len(job["rows"]) == 1000 and (job["state"], job["line"]) == ("done", "More than 1,000")


@pytest.mark.parametrize("only, taken", [
    ([], {"a.ts", "src/b.ts", "src/deep/c.py", "lib/src/d.ts", "srcs/e.ts"}), (["*.ts"], {"a.ts", "src/b.ts", "lib/src/d.ts", "srcs/e.ts"}),
    (["src/"], {"src/b.ts", "src/deep/c.py", "lib/src/d.ts"}), (["./src"], {"src/b.ts", "src/deep/c.py", "lib/src/d.ts"}),
    (["src/*.ts"], {"src/b.ts", "lib/src/d.ts"}), (["lib/**.ts"], {"lib/src/d.ts"}), (["!*.ts"], {"src/deep/c.py"}),
    (["*.ts", "!src/", " "], {"a.ts", "srcs/e.ts"}), (["*.py", "a.ts"], {"a.ts", "src/deep/c.py"}), (["A.ts", "[ab].ts"], set()),
    # "**/" is also no folder at all, as in every editor
    (["**/*.ts"], {"a.ts", "src/b.ts", "lib/src/d.ts", "srcs/e.ts"}), (["src/**/*.py", "src/**/b.ts"], {"src/deep/c.py", "src/b.ts"}),
    (["!**/*.ts"], {"src/deep/c.py"}), (["s**/b.ts"], {"src/b.ts"}), (["**/src/"], {"src/b.ts", "src/deep/c.py", "lib/src/d.ts"}),
])
def test_only_in(only, taken):
    fits = wanted(only)
    assert {name for name in ("a.ts", "src/b.ts", "src/deep/c.py", "lib/src/d.ts", "srcs/e.ts") if fits(name)} == taken


def test_two_stars_inside_a_name_are_no_folder():
    assert not wanted(["s**/b.ts"])("sb.ts") and wanted(["src/**/b.ts"])("src/b.ts")


@scenario
async def test_the_search_looks_only_there(w, tmp_path):
    repo = Repo(tmp_path / "p", w.home)
    for name in ("a.ts", "src/b.ts", "src/c.py"):
        repo.write(name, "found\n")
    job = await search(w, repo.root, "found", only=["src/", "!*.py"])
    assert [row["path"] for row in job["rows"]] == ["src/b.ts"]


def test_long_lines_are_cut_around_the_place():
    text = "ü" * 1000 + "😀found" + "z" * 1000
    row, = hits(text, pattern("found", True, False, False))
    assert len(row["text"]) == 300 and (row["line"], row["col"], row["len"]) == (1, 1002, 5)
    assert row["text"].encode("utf-16-le")[2 * row["at"]:2 * (row["at"] + 5)].decode("utf-16-le") == "found"
    near_end, = hits("z" * 1000 + "found", pattern("found", True, False, False))
    assert near_end["text"].endswith("found") and len(near_end["text"]) == 300
    short, = hits("  found", pattern("found", True, False, False))
    assert "at" not in short and short["text"] == "  found"


def test_an_expression_sees_one_line_at_a_time():
    assert [row["line"] for row in hits("a\nb\n a b\n", pattern(r"a\s+b", True, False, True))] == [3]
    assert [(row["line"], row["text"]) for row in hits("x \n\n  y", pattern(r"\s+", True, False, True))] == [(1, "x "), (3, "  y")]


@pytest.mark.parametrize("q, text, lines", [
    (r"\}(?!\s*else)", "}\nelse {\n} else {\n", [1]), (r"(?<!\s)foo", "a\nfoo\n foo\n", [2]), (r"foo\Z", "foo\nfoo bar\nfoo\n", [1, 3]),
    (r"\Afoo", "a foo\nfoo\n", [2]), (r"foo(?=\s*$)", "foo\n\nbar foo x\n", [1]),
])
def test_what_an_expression_looks_ahead_and_behind_for_ends_with_the_line(q, text, lines):
    assert [row["line"] for row in hits(text, pattern(q, True, False, True))] == lines


@pytest.mark.parametrize("q, text", [("(?i)foo", "FOO"), ("(?x) f o o  # the word", "foo"), ("(?i)(?s)f.o|bar", "FOO"), ("foo|bar", "foo")])
def test_whole_words_of_an_expression_that_begins_with_switches(q, text):
    """Python wants them at the very beginning, on 3.10 as well as on 3.14."""
    rows = hits(f"a {text}s\nx{text}\na {text} b\n", pattern(q, True, True, True))
    assert [(row["line"], row["col"], row["len"]) for row in rows] == [(3, 2, 3)]


@scenario
async def test_fifty_thousand_files(w, tmp_path):
    """Quick enough to wait for, and stopped at once when he does not want to."""
    repo = Repo(tmp_path / "p", w.home)
    for folder in range(100):
        (repo.root / f"d{folder}").mkdir()
        for i in range(500):
            (repo.root / f"d{folder}" / f"f{i}.py").write_text(f"def f{i}():\n    return {folder}\n")
    repo.git("add", "-A")
    began = time.monotonic()
    found = await do(w, "code.names", root=str(repo.root))
    names_took = time.monotonic() - began
    assert len(found["names"]) == 50_000 and found["more"] is False
    began = time.monotonic()
    job = await search(w, repo.root, "return 99")
    took = time.monotonic() - began
    print(f"\n50,000 files: names {names_took:.2f} s, search {took:.2f} s")
    assert len(job["rows"]) == 500 and names_took < 5 and took < 15
    slow = await do(w, "code.search", root=str(repo.root), q="nowhere", case=True, word=False, regex=False, only=[])
    began = time.monotonic()
    assert (await w.b.req("job.cancel", id=slow["job"]))["ok"]
    await eventually(lambda: w.app.jobs.all[slow["job"]]["state"] == "cancelled", 5)
    assert time.monotonic() - began < 3
