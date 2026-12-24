"""term.* and the topic `terms`, as the app meets them: the real agent, a real tmux in a folder of the test."""
import asyncio
import json
import os

import pytest
from test_agent_core_world import eventually

from vpc.agent.context import VpcError
from vpc.tests.data.term_files.terms import SIZE, desk, do, new, own_shell, refused, rows, shows, text, view  # noqa: F401


def scenario(work):
    def test(tmp_path):
        async def run():
            async with desk() as w:
                await work(w, tmp_path)
        asyncio.run(run())
    test.__name__, test.__doc__ = work.__name__, work.__doc__
    return test


async def type_line(w, term, line):
    await do(w, "term.paste", id=term, text=line)
    await w.terms.tmux("send-keys", "-t", f"={term}:", "Enter")


@scenario
async def test_new_history_paste_rename_close_and_the_list(w, tmp_path):
    term = await new(w, tmp_path, title="build")
    await shows(w, term, "$")
    row, = await rows(w)
    assert row == {"id": term, "title": "build", "root": False, "folder": str(tmp_path), "command": "bash",
                   "created": row["created"], "dead": False, "status": None, "viewers": 0}
    await type_line(w, term, "echo $((6*7))-$TERM-$COLORTERM-$CLAUDE_CODE_TMUX_TRUECOLOR-$DISPLAY; tput cols")
    await shows(w, term, "42-tmux-256color-truecolor-1-:9\n100")
    await do(w, "term.rename", id=term, title="other; #(id)")
    assert (await rows(w))[0]["title"] == "other; #(id)"
    await do(w, "term.close", id=term, everything=False)
    assert await rows(w) == []
    for act, more in (("attach", SIZE), ("history", {"lines": 1}), ("paste", {"text": "x"}), ("rename", {"title": "x"}),
                      ("close", {"everything": True})):
        assert (await refused(w, f"term.{act}", id=term, **more))["code"] == "not_found"


@scenario
async def test_nothing_of_the_agent_is_in_the_shell(w, tmp_path):
    os.environ["VPC_LEAK"] = "GEHEIM"
    try:
        term = await new(w, tmp_path)
        await type_line(w, term, "env | sort; echo EN''D")
        seen = await shows(w, term, "\nEND")
        assert "GEHEIM" not in seen and "HOME=" in seen
        # as in a terminal at the PC: a tmux that he starts in there would refuse to run inside another one
        assert "TMUX" not in {line.partition("=")[0] for line in seen.splitlines()}
        assert "GEHEIM" not in await w.terms.tmux("show-environment", "-g")
    finally:
        del os.environ["VPC_LEAK"]


@pytest.mark.parametrize("name", ["a b ;#(touch PWNED)", "ends;", "#{pid}", "-x", "é 'q' \"d\" $(id)", "~", "a\nb\tc"])
def test_a_folder_is_only_a_folder(tmp_path, name):
    folder = tmp_path / name
    folder.mkdir()

    async def work(w, _):
        term = await new(w, folder)
        await shows(w, term, "$")
        assert (await rows(w))[0]["folder"] == str(folder)
        await type_line(w, term, "touch here")
        await eventually(lambda: (folder / "here").exists(), 8)
        assert not list(tmp_path.rglob("PWNED"))
    scenario(work)(tmp_path)


def test_a_folder_whose_name_is_no_utf8(tmp_path):
    raw = os.path.join(os.fsencode(tmp_path), b"caf\xe9")
    os.mkdir(raw)

    async def work(w, _):
        from vpc.common.protocol import b64u
        term = (await do(w, "term.new", folder_b=b64u(raw), **SIZE))["id"]
        await type_line(w, term, "touch here")
        await eventually(lambda: os.path.exists(os.path.join(raw, b"here")), 8)
        assert (await rows(w))[0]["title"] == "caf\ufffd"
        assert (await do(w, "term.folders"))["recent"] == []        # it could not be sent back from there
    scenario(work)(tmp_path)


@scenario
async def test_a_folder_that_is_none_or_is_closed(w, tmp_path):
    shut = tmp_path / "shut"
    shut.mkdir(0o600)
    for folder in ("/nowhere/at/all", "/etc/passwd", str(shut)):
        assert (await refused(w, "term.new", folder=folder, **SIZE))["code"] == "not_found"
    for folder in ("relative", "/a/../b", "/a\0b"):
        assert (await refused(w, "term.new", folder=folder, **SIZE))["code"] == "bad_args"
    assert await rows(w) == []


@scenario
async def test_the_name_of_a_folder_cannot_forge_a_row(w, tmp_path):
    """tmux prints it as it is, tabs and line breaks too. Here it says that another terminal has ended well, so that the
    next look would close it, and that its own is gone."""
    other = await new(w, tmp_path, title="build")
    meta = json.dumps({"title": "x", "folder": "/", "root": False}).encode()
    import base64
    ended = "\t".join([other, base64.b64encode(meta).decode(), "1", "1", "1", "0", "1", "0", "0", "0", "1"])
    trap = tmp_path / f"a\n{ended}\nb"
    trap.mkdir()
    term = await new(w, trap, title="trap")
    await shows(w, term, "$")
    listed = await rows(w)
    found = {row["id"]: row for row in listed}
    assert len(listed) == 2 and not found[other]["dead"] and found[other]["title"] == "build"
    assert found[term]["folder"] == str(trap) and found[term]["title"] == "trap"
    from vpc.agent.term import idle
    await idle.sweep(w.terms, 1e12)
    assert len(await rows(w)) == 0          # both only idle for ages: ended for that, not for the row
    other = await new(w, tmp_path, title="build")
    await new(w, trap, title="trap")
    await idle.sweep(w.terms, 0)
    assert len(await rows(w)) == 2
    lines, real = [], w.terms.tmux.run

    async def run(*args, **more):
        lines.append(args[-1])
        return await real(*args, **more)
    w.terms.tmux.run = run
    assert len(await w.terms.tmux.panes()) == len(await w.terms.tmux.panes()) == 2
    marks = {line.rpartition("}")[2] for line in lines}         # what stands around such names is new at every look
    assert len(marks) == 2 and all(len(mark) == 32 for mark in marks)


@scenario
async def test_at_most_eight_also_when_they_are_asked_for_at_once(w, tmp_path):
    async def one():
        try:
            return await w.terms.new(str(tmp_path), None, 80, 24, {})
        except VpcError as error:
            return error.code
    made = await asyncio.gather(*(one() for _ in range(10)))
    assert made.count("busy") == 2 and len(set(made)) == 9 and len(await rows(w)) == 8


@scenario
async def test_ids_that_are_none(w, tmp_path):
    await new(w, tmp_path)
    for term in ("", "t123", "t0000000g", "=", "t00000000", "*", "t00000000:", "c0123456789", "c*", "rc-x"):
        for act, more in (("attach", SIZE), ("history", {"lines": 1}), ("paste", {"text": "x"})):
            assert (await refused(w, f"term.{act}", id=term, **more))["code"] == "not_found"
    assert len(await rows(w)) == 1


@scenario
async def test_a_paste_types_no_keys(w, tmp_path):
    """An escape could end the paste and go on as typed keys; ^C and ^D are keys too."""
    term = await new(w, tmp_path)
    await type_line(w, term, "cat -A")
    await shows(w, term, "cat -A\n")
    await type_line(w, term, "a\x1b[201~b\x03c\x04d\x9be\tf\x7fg\r\nzwei ä 你")
    seen = await shows(w, term, "\nzwei M-CM-$ M-dM-=M- $")
    assert "a[201~bcde^Ifg$\n" in seen                              # as cat got it: one tab, no other key


@scenario
async def test_many_lines_arrive_as_one_paste(w, tmp_path):
    """A program that knows pastes gets the marks around it; bash runs nothing before Enter."""
    term = await new(w, tmp_path)
    await shows(w, term, "$")
    await do(w, "term.paste", id=term, text="echo eins-$((1+1))\necho zwei-$((1+1))\n")
    await shows(w, term, "echo zwei")
    await asyncio.sleep(0.3)
    assert "eins-2" not in await text(w, term)
    await w.terms.tmux("send-keys", "-t", f"={term}:", "Enter")
    seen = await shows(w, term, "zwei-2")
    assert "eins-2" in seen


@scenario
async def test_a_megabyte_arrives_whole(w, tmp_path):
    term = await new(w, tmp_path)
    await type_line(w, term, "stty raw -echo; head -c 999999 > got; stty sane; echo do''ne")
    await asyncio.sleep(0.3)
    sent = ("0123456789" * 9 + "abcdefghi\n") * 10_000
    await do(w, "term.paste", id=term, text=sent)
    await shows(w, term, "done", 20)
    assert (tmp_path / "got").read_bytes() == sent.replace("\n", "\r")[:999_999].encode()


@scenario
async def test_a_long_history_fits_into_one_message(w, tmp_path):
    term = await new(w, tmp_path, cols=500, rows=5)
    await type_line(w, term, "yes $(printf 'é%.0s' {1..400}) | head -9000; echo EN''D")
    await shows(w, term, "\nEND", 20)
    found = await text(w, term, 10_000)
    assert len(json.dumps(found)) < 4 << 20 and "\nEND" in found and len(found) > 300_000 and found.startswith("é" * 400)
    short = await text(w, term, 1)
    assert short.count("\n") < 10


@scenario
async def test_where_a_new_one_can_begin(w, tmp_path):
    projects = tmp_path / "CODE"
    for name in ("zeta", "Alpha", ".hidden"):
        (projects / name).mkdir(parents=True)
    w.app.config["projects_roots"] = [str(projects), "/nowhere"]
    found = await do(w, "term.folders")
    assert found == {"home": os.path.expanduser("~"), "recent": [],
                     "projects": [{"name": "Alpha", "path": f"{projects}/Alpha"}, {"name": "zeta", "path": f"{projects}/zeta"}]}
    for name in ("zeta", "Alpha", "zeta"):
        await do(w, "term.close", id=await new(w, projects / name), everything=False)
    assert (await do(w, "term.folders"))["recent"] == [f"{projects}/zeta", f"{projects}/Alpha"]
    (projects / "zeta").rmdir()
    assert (await do(w, "term.folders"))["recent"] == [f"{projects}/Alpha"]
    await w.restart()
    w.b = await w.browser(unlocked=True)
    assert (await do(w, "term.folders"))["recent"] == [f"{projects}/Alpha"]


@scenario
async def test_the_list_holds_those_of_root_too(w, tmp_path):
    term = await new(w, tmp_path)
    root = {"id": "t99999999", "title": "journal", "root": True, "folder": "/var/log", "command": "journalctl",
            "created": 1, "dead": False, "status": None, "viewers": 0}
    w.root.answers["read"] = [root]
    assert [row["id"] for row in await rows(w)] == ["t99999999", term]
    w.root.answers["read"] = VpcError("failed", "tmux of root does not answer")
    assert [row["id"] for row in await rows(w)] == [term]


@scenario
async def test_what_is_typed_stands_in_no_log(w, tmp_path):
    term = await new(w, tmp_path)
    await do(w, "term.paste", id=term, text="echo GEHEIM")
    await text(w, term)
    await do(w, "term.close", id=term, everything=False)
    assert [line["detail"]["act"] for line in w.root.lines()] == ["term.new", "term.close"]
    assert "GEHEIM" not in json.dumps(w.root.calls)


@scenario
async def test_a_locked_pc_shows_no_terminal(w, tmp_path):
    term = await new(w, tmp_path)
    w.b = await w.browser("laptop")
    for act, more in (("term.folders", {}), ("term.new", SIZE), ("term.attach", {"id": term, **SIZE}),
                      ("term.history", {"id": term, "lines": 5}), ("term.paste", {"id": term, "text": "x"}),
                      ("term.rename", {"id": term, "title": "x"}), ("term.close", {"id": term, "everything": True})):
        assert (await refused(w, act, **more))["code"] == "locked"
    assert (await w.b.ask("sub", topic="terms", args={}))["code"] == "locked"
