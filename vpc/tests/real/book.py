"""What was seen on a real PC: the cells that `run.py girni|mercy` takes into the table, and what has never run on one.
Only row ids, results and reasons are written, never what a PC answered: that may hold names, logs and addresses."""
import json
import os
from pathlib import Path

from vpc.tests.machines import names

OUT = Path(__file__).resolve().parents[1] / "machines" / "out" / "real"
said: list[str] = []                 # printed at the end of a test run
ran: set[str] = set()                # the rows that worked in this process, also without a column


def column() -> str | None:
    """`VPC_REAL_PC` names this PC's column; no program asks a PC for its name."""
    name = os.environ.get("VPC_REAL_PC", "")
    return name if name in names.REAL else None


def _read(file: str) -> dict:
    try:
        return json.loads((OUT / f"{file}.json").read_text())
    except (FileNotFoundError, ValueError):
        return {}


def note(row: str, result: str = "works", why: str = "", file: str = "results") -> None:
    """One cell of this PC's column; without a column nothing is written."""
    if result == "works":
        ran.add(row)
    name = column()
    if not name:
        return
    told = _read(file)
    told.setdefault(name, {})[row] = {"result": result, "why": why}
    OUT.mkdir(parents=True, exist_ok=True)
    new = OUT / f".{file}.{os.getpid()}"
    new.write_text(json.dumps(told, indent=1, sort_keys=True))
    os.replace(new, OUT / f"{file}.json")


def never_run() -> list[str]:
    """Every action id and every settings row that has not worked on any real PC (tests.md 3)."""
    from vpc.agent.areas.settings_rows import ROWS
    from vpc.common import registry
    done = ran | {row for file in ("results", "with_him") for cells in _read(file).values()
                  for row, cell in cells.items() if cell.get("result") == "works"}
    actions = sorted(set(registry.load()) - done)
    rows = sorted(f"setting.{row.id}" for row in ROWS if f"setting.{row.id}" not in done)
    return [f"{len(actions)} actions have never run on a real PC: {', '.join(actions)}",
            f"{len(rows)} settings rows whose effect nobody has seen there: {', '.join(rows)}"]
