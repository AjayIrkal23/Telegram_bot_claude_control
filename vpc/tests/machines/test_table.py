"""The rules of the table and of the runner, each with a mistake planted on purpose (test-machines.md 3). No machine."""
import asyncio
import json
from pathlib import Path

from vpc.tests.machines import names, report, run, table
from vpc.tests.machines.case import Case, World

ROWS = {"apps.open": table.Row("apps.open", "apps"), "net.warp": table.Row("net.warp", "net"),
        "disaster.power_cut": table.Row("disaster.power_cut", "disaster")}
FILES = {"vpc/agent/areas/desktop.py": "1", "vpc/agent/network/speed.py": "2", "vpc/common/registry.py": "3"}


def case(do=None, proof=None, **more) -> Case:
    async def nothing(world):
        return "done"

    async def writes(world, told):
        (world.out / "proof.txt").write_text(told)
    return Case(do or nothing, proof or writes, **more)


def cells(row: str, **cell) -> dict:
    return {column: {row: dict(cell)} for column in names.BUILT}


def evidence(out: Path, row: str) -> None:
    for column in names.BUILT:
        (out / column / row).mkdir(parents=True, exist_ok=True)
        (out / column / row / "proof.txt").write_text("seen")


def only(row: str) -> dict:
    return {row: ROWS[row]}


def test_a_row_without_a_case_and_a_case_without_a_row():
    wrong = table.check(ROWS, {"apps.open": case(), "apps.typo": case()})
    assert "a case for a row that does not exist: apps.typo" in wrong
    assert "no case: net.warp" in wrong and "no case: apps.open" not in wrong


def test_every_column_needs_a_cell(tmp_path):
    wrong = table.check(only("apps.open"), {"apps.open": case()}, {"22.04-x11": {}}, tmp_path)
    assert wrong == ["22.04-x11: apps.open has no result for this build"]


def test_what_a_cell_may_not_be(tmp_path):
    def told(**cell):
        return table.check(only("apps.open"), {"apps.open": case()}, cells("apps.open", **cell), tmp_path)
    assert "22.04-x11: apps.open has no result" in told(result="ok")
    assert "22.04-x11: apps.open fails: it broke" in told(result="fails", why="it broke")
    assert "22.04-x11: apps.open is 'not here' without a reason" in told(result="not here", why=" ")
    assert "22.04-x11: apps.open works without evidence" in told(result="works")
    evidence(tmp_path, "apps.open")
    assert told(result="works") == []


def test_not_here_in_every_machine_is_only_for_what_section_6_names(tmp_path):
    for row in ("apps.open", "net.warp"):
        found = table.check(only(row), {row: case()}, cells(row, result="not here", why="no card"), tmp_path)
        assert found == ([] if row == "net.warp" else
                         ["apps.open is 'not here' in every machine (no card), and section 6 does not name it"])
    some = cells("apps.open", result="not here", why="no card")
    some["22.04-x11"]["apps.open"] = {"result": "works"}
    evidence(tmp_path, "apps.open")
    assert table.check(only("apps.open"), {"apps.open": case()}, some, tmp_path) == []


def test_a_cell_holds_for_a_newer_release_only_while_the_files_of_its_area_are_the_same(tmp_path):
    cell = {"result": "works", "sum": table.area_sum(FILES, "apps")}
    evidence(tmp_path, "apps.open")

    def wrong(files):
        return table.check(only("apps.open"), {"apps.open": case()}, cells("apps.open", **cell), tmp_path, files)
    assert wrong(FILES) == []
    assert wrong(FILES | {"vpc/agent/network/speed.py": "changed"}) == []          # another area
    assert len(wrong(FILES | {"vpc/agent/areas/desktop.py": "changed"})) == 3      # its own
    assert len(wrong(FILES | {"vpc/common/registry.py": "changed"})) == 3          # the core belongs to every area
    assert wrong(FILES | {"agent.py": "changed"}) == []                             # the bot is the chat's, not apps'
    for area, path in (("chat", "agent.py"), ("page", "web/index.html")):
        assert table.area_sum(FILES, area) != table.area_sum(FILES | {path: "changed"}, area), area


def test_a_case_that_takes_long_is_named_as_open(tmp_path):
    rows = {"apps.open": table.Row("apps.open", "apps", soak=True)}
    wrong = table.check(rows, {"apps.open": case(soak=True)}, {"22.04-x11": {}}, tmp_path)
    assert wrong == ["22.04-x11: apps.open takes long and was left out (--soak)"]


def test_the_rows_come_from_the_code_and_from_the_specification():
    rows = table.rows()
    for row in ("auth.lock", "topic.services", "cmd.vpc.status", "cmd.chat.lock", "page.wifi", "page.term.tabs",
                "setup.golive", "join.bots", "disaster.disk_full"):
        assert row in rows, row
    assert rows["disaster.power_cut"].columns == table.MACHINE
    assert rows["disaster.firewall"].columns == table.BOTH and not rows["disaster.firewall"].soak
    assert rows["disaster.server_away_long"].soak
    assert rows["join.slow"].columns == ("joined",)
    assert len([r for r in rows if r.startswith("disaster.")]) == 22
    for pattern in table.ONLY_REAL:                  # a mistyped pattern would excuse nothing, or the wrong rows
        assert [r for r in rows if table.fnmatch(r, pattern)], pattern


def test_which_reason_a_column_gets():
    told = case(not_here={"server": "no screen", "26.04": "not yet", "22.04-x11": "this one"})
    assert [told.reason(c) for c in ("22.04-server", "26.04-wayland", "22.04-x11", "24.04-wayland")] == \
        ["no screen", "not yet", "this one", None]
    assert case(not_here={"all": "never"}).reason("joined") == "never"


class Bench:
    """A bench without a machine. `short`: how often memory runs out under a case."""

    def __init__(self, short: int = 0):
        self.machine, self.made, self.short, self.starved = None, 0, short, False

    async def world(self, case, out: Path) -> World:
        if self.machine is None:
            self.machine, self.made = object(), self.made + 1
        self.starved, self.short = self.short > 0, max(0, self.short - 1)
        return World(self.machine, None, None, out)

    async def drop(self) -> None:
        self.machine, self.starved = None, False


async def boom(world):
    raise RuntimeError("the page did not answer")


async def hangs(world):
    await asyncio.sleep(30)


def column_run(out: Path, cases: dict, bench: Bench, release: str = "r1", rows=("apps.open", "net.warp")) -> dict:
    asyncio.run(run.column_run("22.04-x11", list(rows), cases, out, bench, {"release": release}, table_rows=ROWS))
    return run.results(out, "22.04-x11")


def test_a_case_that_throws_fails_with_evidence_and_the_next_one_gets_a_clean_machine(tmp_path):
    bench = Bench()
    done = column_run(tmp_path, {"apps.open": case(boom), "net.warp": case()}, bench)
    assert done["apps.open"]["result"] == "fails" and "did not answer" in done["apps.open"]["why"]
    assert "RuntimeError" in (tmp_path / "22.04-x11/apps.open/error.txt").read_text()
    assert done["net.warp"]["result"] == "works" and bench.made == 2


def test_a_case_that_hangs_or_leaves_the_machine_changed_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "TIMEOUT", 0.05)
    bench = Bench()
    done = column_run(tmp_path, {"apps.open": case(hangs), "net.warp": case(undo=boom)}, bench)
    assert done["apps.open"]["why"] == "it did not end within 0 s"
    assert done["net.warp"]["result"] == "fails" and "left the machine changed" in done["net.warp"]["why"]
    assert bench.made == 2 and bench.machine is None


def test_a_proof_that_writes_nothing_does_not_count(tmp_path):
    async def silent(world, told):
        pass
    (tmp_path / "22.04-x11/apps.open").mkdir(parents=True)
    (tmp_path / "22.04-x11/apps.open/proof.txt").write_text("of an earlier run")
    done = column_run(tmp_path, {"apps.open": case(proof=silent)}, Bench())
    assert done["apps.open"]["result"] == "fails" and "no evidence" in done["apps.open"]["why"]


def test_a_stopped_run_goes_on_and_a_new_release_or_a_failure_runs_again(tmp_path):
    seen = []

    async def count(world):
        seen.append(world.out.name)
        return "done"
    cases = {"apps.open": case(count), "net.warp": case(boom)}
    column_run(tmp_path, cases, Bench())
    column_run(tmp_path, cases, Bench())
    assert seen == ["apps.open"]
    column_run(tmp_path, cases, Bench(), release="r2")
    assert seen == ["apps.open", "apps.open"]


def test_when_memory_runs_out_a_case_runs_once_more_and_has_no_result_after_that(tmp_path):
    once = column_run(tmp_path, {"apps.open": case()}, Bench(short=1), rows=["apps.open"])
    assert once["apps.open"]["result"] == "works"
    twice = column_run(tmp_path, {"apps.open": case(boom)}, Bench(short=2), release="r2", rows=["apps.open"])
    assert twice == {}


def test_a_column_where_a_case_has_a_reason_never_starts_it(tmp_path):
    bench = Bench()
    done = column_run(tmp_path, {"apps.open": case(boom, not_here={"x11": "only on Wayland"})}, bench,
                      rows=["apps.open"])
    assert (done["apps.open"]["result"], done["apps.open"]["why"]) == ("not here", "only on Wayland")
    assert bench.made == 0


def test_a_real_pc_starts_no_case_and_takes_only_what_its_own_tests_wrote(tmp_path, monkeypatch):
    (tmp_path / "real").mkdir()
    (tmp_path / "real/results.json").write_text(json.dumps({"girni": {"apps.open": {"result": "works"}}}))
    (tmp_path / "real/with_him.json").write_text(json.dumps({"mercy": {"net.warp": {"result": "fails"}}}))
    monkeypatch.setattr(run.every_case, "load", lambda: {row: case(boom) for row in table.rows()})
    assert run.main(["girni"], out=tmp_path) == 0
    done = run.results(tmp_path, "girni")
    assert done["apps.open"]["result"] == "works" and (tmp_path / "girni/apps.open/answer.json").is_file()
    assert done["net.warp"] == {"result": "not here", "why": run.REAL_WHY, "release": "real"}
    assert run.main(["mercy"], out=tmp_path) == 1


def test_the_check_names_the_rows_without_a_case_and_ends_with_1(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run.every_case, "load", lambda: {"apps.open": case()})
    assert run.main(["--check"], out=tmp_path) == 1
    said = capsys.readouterr().out
    rows = len(table.rows())
    assert "no case: auth.lock" in said and "no case: apps.open" not in said
    assert said.endswith(f"{rows} rows, {rows - 1} without a case, 0 other mistakes\n")


def test_shards_keep_the_rows_of_an_area_together():
    rows = {f"{area}.{n}": table.Row(f"{area}.{n}", area) for area in ("apps", "net", "files") for n in (1, 2)}
    parts = run.shards(list(rows), rows, 4)
    assert sorted(map(len, parts)) == [2, 2, 2]
    assert all(len({row.split(".")[0] for row in part}) == 1 for part in parts)


def test_the_report_says_every_cell_in_words_and_links_its_evidence(tmp_path):
    run.keep(tmp_path, "22.04-x11", "apps.open", {"result": "fails", "why": "<b>no</b>", "seconds": 90})
    evidence(tmp_path, "apps.open")
    report.write(tmp_path, only("apps.open") | {"join.off": table.Row("join.off", "join", ("joined",))})
    told = json.loads((tmp_path / "table.json").read_text())
    assert told["minutes"]["22.04-x11"] == {"apps": 1.5}
    text = (tmp_path / "table.html").read_text()
    assert "&lt;b&gt;no&lt;/b&gt;" in text and 'href="22.04-x11/apps.open/proof.txt"' in text
    assert ">not tried<" in text and "&ndash;" in text and 'name="viewport"' in text
