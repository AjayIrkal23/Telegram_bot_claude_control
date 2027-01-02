"""Runs the cases and writes the table (test-machines.md 3).

    run.py <column> [row…]      one column or some rows; goes on where it was stopped
        --shards N  N machines of the column share the rows     --soak   also the cases of over 10 minutes
        --fresh     from the plain image, not from a snapshot    --twice  two real runs
        --release <folder>  the files of vpc/release.sh in place of the working copy
    run.py --check              the rows without a case, and the cells that do not hold for this state
    run.py --joined             the column of two machines

Ends with 0 only when every row asked for is `works`, or `not here` with a reason."""
import argparse
import asyncio
import fcntl
import json
import os
import signal
import sys
import tempfile
import time
import traceback
from pathlib import Path

if __package__ in (None, ""):               # started as a file: import from the folder that holds vpc/
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from vpc.tests.machines import cases as every_case  # noqa: E402
from vpc.tests.machines import names, report, table  # noqa: E402
from vpc.tests.machines.case import Held  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
TIMEOUT, SOAK_TIMEOUT = 600, 3600
REAL_WHY = "no test of a real PC does this: it is done on a machine"


def results(out: Path, column: str) -> dict:
    try:
        return json.loads((out / f"{column}.json").read_text())
    except (FileNotFoundError, ValueError):
        return {}


def keep(out: Path, column: str, row: str, cell: dict | None) -> None:
    """One cell into the file of the column, whole or not at all: a run that is stopped keeps what it has. Runs of
    other rows of the column may write at the same time."""
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f".{column}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cells = results(out, column)
        if cell is None:
            cells.pop(row, None)
        else:
            cells[row] = cell
        new = out / f".{column}.json.{os.getpid()}"
        new.write_text(json.dumps(cells, indent=1, sort_keys=True))
        os.replace(new, out / f"{column}.json")


async def one(bench, case, out: Path, limit: float) -> tuple[str | None, str, bool]:
    """(result or None for none, why, the machine is spoiled)."""
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*"):
        if old.is_file():
            old.unlink()
    world = None
    try:
        world = await bench.world(case, out)
        await asyncio.wait_for(_do(case, world), limit)
        if not any(out.iterdir()):
            raise AssertionError("the proof wrote no evidence")
        result, why, spoiled = "works", "", case.breaks
    except asyncio.TimeoutError:                    # only the limit: one inside a case comes from _do as another
        result, why, spoiled = "fails", f"it did not end within {limit:.0f} s", True
    except Held as error:
        result, why, spoiled = None, str(error), True
    except Exception as error:
        (out / "error.txt").write_text(traceback.format_exc())
        first = (str(error).strip().splitlines() or [""])[0]
        result, why, spoiled = "fails", f"{type(error).__name__}: {first}"[:300], True
    if case.undo and world is not None and result == "works":
        try:
            await asyncio.wait_for(case.undo(world), limit)
        except Exception as error:
            (out / "undo.txt").write_text(traceback.format_exc())
            result, why, spoiled = "fails", f"it left the machine changed: {error}"[:300], True
    return result, why, spoiled


async def _do(case, world) -> None:
    try:
        await case.proof(world, await case.do(world))
    except asyncio.TimeoutError as error:
        raise RuntimeError(f"something did not answer in time: {error}".rstrip(": ")) from error


async def column_run(column: str, rows: list[str], cases: dict, out: Path, bench, stamp: dict, soak: bool = False,
                     again: bool = False, table_rows: dict | None = None) -> None:
    """One machine after the other, one row after the other. `stamp`: {"release": sha, "files": path -> sha or None}."""
    table_rows = table_rows or table.rows()
    files = stamp.get("files")
    try:
        for row_id in rows:
            row, case = table_rows[row_id], cases.get(row_id)
            if case is None or column not in row.columns or (case.soak and not soak):
                continue
            old = results(out, column).get(row_id)
            if not again and old and old.get("result") != "fails" and old.get("release") and \
                    table.current(old, row.area, files) and (files is not None or old["release"] == stamp["release"]):
                continue                                        # done for this build: go on where it was stopped
            cell = {"release": stamp["release"], "sum": table.area_sum(files, row.area) if files else None}
            why = case.reason(column)
            if why:
                keep(out, column, row_id, cell | {"result": "not here", "why": why, "seconds": 0})
                continue
            began = time.monotonic()
            for attempt in (1, 2):
                result, why, spoiled = await one(bench, case, out / column / row_id,
                                                 case.limit or (SOAK_TIMEOUT if case.soak else TIMEOUT))
                starved = bench.starved
                if spoiled or starved:
                    await bench.drop()
                if not starved:                                 # memory ran out: no result, once again by itself
                    break
                result, why = None, "memory was short"
            cell |= {"result": result, "why": why, "seconds": round(time.monotonic() - began), "at":
                     time.strftime("%Y-%m-%d %H:%M")}
            keep(out, column, row_id, cell if result else None)
            print(f"{column} {row_id}: {result or 'no result:'} {why}".rstrip(), flush=True)
    finally:
        await bench.drop()


def real(column: str, table_rows: dict, out: Path) -> None:
    """A real PC: what vpc/tests/real and with_him.py wrote, and the reason for every other row. Starts no case."""
    told = {}
    for name in ("results", "with_him"):
        try:
            told |= json.loads((out / "real" / f"{name}.json").read_text()).get(column, {})
        except (FileNotFoundError, ValueError):
            pass
    for row_id in table_rows:
        cell = told.get(row_id) or {"result": "not here", "why": REAL_WHY}
        keep(out, column, row_id, {**cell, "release": "real"})
        if told.get(row_id):
            (out / column / row_id).mkdir(parents=True, exist_ok=True)
            (out / column / row_id / "answer.json").write_text(json.dumps(cell, indent=1))


def shards(rows: list[str], table_rows: dict, count: int) -> list[list[str]]:
    """Rows of one area stay on one machine: the undo of one is the start of the next."""
    areas: dict[str, list[str]] = {}
    for row_id in rows:
        areas.setdefault(table_rows[row_id].area, []).append(row_id)
    parts: list[list[str]] = [[] for _ in range(count)]
    for group in sorted(areas.values(), key=len, reverse=True):
        min(parts, key=len).extend(group)
    return [part for part in parts if part]


def stamp_of(folder: str) -> dict:
    """What is being tried: the release.json of the tree or of the release folder."""
    from vpc.tests.machines import tree
    if folder:
        tree.RELEASE = Path(folder).resolve()
    with tempfile.TemporaryDirectory(prefix="vpcm-") as scratch:
        made, sha = tree.package(Path(scratch) / "release")
        return {"release": sha, "files": json.loads((made / "release.json").read_text())["files"]}


async def run(options, column: str, table_rows: dict, cases: dict, out: Path, stamp: dict) -> int:
    from vpc.tests.machines.bench import Bench, described
    why = described(column)
    if why:
        print(why, file=sys.stderr)
        return 2
    wanted = options.rows or [r for r, row in table_rows.items() if column in row.columns]
    unknown = [r for r in wanted if r not in table_rows]
    if unknown:
        print(f"no such row: {', '.join(unknown)}", file=sys.stderr)
        return 2
    for _ in range(2 if options.twice else 1):
        await asyncio.gather(*(column_run(column, part, cases, out, Bench(column, out, options.fresh), stamp,
                                          options.soak, options.twice, table_rows)
                               for part in shards(wanted, table_rows, max(1, min(4, options.shards)))))
    chosen = {row: table_rows[row] for row in wanted if column in table_rows[row].columns}
    mine = {row: cell for row, cell in results(out, column).items() if row in chosen}
    wrong = table.check(chosen, {r: c for r, c in cases.items() if r in chosen}, {column: mine}, out, stamp["files"],
                        options.soak)
    print("\n".join(wrong[:30]) + (f"\n… and {len(wrong) - 30} more" if len(wrong) > 30 else ""))
    return 1 if wrong else 0


def main(argv: list[str], out: Path = OUT) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("column", nargs="?")
    parser.add_argument("rows", nargs="*")
    for flag in ("--check", "--joined", "--soak", "--fresh", "--twice"):
        parser.add_argument(flag, action="store_true")
    parser.add_argument("--shards", type=int, default=1)
    parser.add_argument("--release", default="")
    options = parser.parse_args(argv)
    if options.joined and options.column:           # `--joined join bot.move`: the first word is a row
        options.rows.insert(0, options.column)
        options.column = None
    elif options.column and options.column not in names.COLUMNS:
        parser.error(f"no such column: {options.column}")
    table_rows, cases = table.rows(), every_case.load()
    column = "joined" if options.joined else options.column
    if options.check:
        told = {c: cells for c in names.COLUMNS if (cells := results(out, c))}
        stamp = stamp_of(options.release) if told else {}
        wrong = table.check(table_rows, cases, told or None, out, stamp.get("files"))
        without = sum(line.startswith("no case: ") for line in wrong)
        print("\n".join(wrong))
        print(f"{len(table_rows)} rows, {without} without a case, {len(wrong) - without} other mistakes")
        return 1 if wrong else 0
    if not column:
        parser.error("a column, or --check, or --joined")
    began = time.monotonic()
    if column in names.REAL:
        real(column, table_rows, out)
        code = 1 if any(cell.get("result") == "fails" for cell in results(out, column).values()) else 0
    else:
        code = asyncio.run(run(options, column, table_rows, cases, out, stamp_of(options.release)))
    report.write(out, table_rows, {column: round((time.monotonic() - began) / 60, 1)})
    return code


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main(sys.argv[1:]))
