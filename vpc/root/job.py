"""One long command of root as it is shown (contracts 12): its note, and the rows and the last line of its output.
jobs.py starts, follows and ends them."""
import importlib
import json
import re
from pathlib import Path

from vpc.common import mask

# ROWS_BYTES counts the rows as they travel: all of a job's rows go in one line of the socket (server.LINE)
ROWS, ROWS_BYTES = 1000, 3 << 20


class Job:
    def __init__(self, job_id: str, note: dict, parse=None):
        self.id, self.note, self.parse = job_id, note, parse
        self.state, self.progress, self.line = "running", None, ""
        self.rows: list[dict] = []
        self.more = False                       # there were more rows than we take
        self._size, self._at, self._rest = 0, 0, b""
        self.ended = 0.0

    def public(self) -> dict:
        out = {"id": self.id, "title": self.note["title"], "kind": self.note["kind"], "state": self.state,
               "progress": self.progress, "line": self.line, "started": self.note["started"], "root": True}
        return {**out, "rows": self.rows} if self.rows or self.parse else out

    def read(self, path: Path, last: bool) -> bool:
        """New lines of the output: a dict that parse makes is a row, everything else is the progress text."""
        try:
            with open(path, "rb") as file:
                file.seek(self._at)
                data = file.read()              # at most OUTPUT_MAX, which the program of the unit keeps to
        except OSError:
            return False
        self._at += len(data)
        *lines, self._rest = re.split(rb"[\r\n]+", self._rest + data)
        if last or len(self._rest) > 65536:
            lines, self._rest = [*lines, self._rest], b""
        changed, said = False, ""
        for raw in lines:
            if not (text := raw.decode("utf-8", "replace").strip()) or self.more:
                continue
            changed, row = True, self._parsed(text)
            if not isinstance(row, dict):
                said = text                     # only the last one is shown, and masking is slow
                continue
            size = len(json.dumps(row))
            if len(self.rows) >= ROWS or self._size + size > ROWS_BYTES:
                self.more = True
            else:
                self.rows.append(row)
                self._size += size
        if said:
            self.line = mask.command(said[:4096])[:300]
        return changed

    def _parsed(self, text: str) -> dict | None:
        try:
            return self.parse(text) if self.parse else None
        except Exception:                       # a line that no longer looks as it used to is still a line
            return None


def name_of(parse) -> str:
    """How the note of a job names its parse, so that the next vpc-root finds it again."""
    if parse is None:
        return ""
    name = f"{parse.__module__}:{parse.__qualname__}"
    if not re.fullmatch(r"vpc\.[\w.]+:\w+", name):
        raise ValueError("parse has to be a plain function of a module of vpc")
    return name


def named(name: str):
    if not name:
        return None
    module, _, function = name.partition(":")
    try:
        return getattr(importlib.import_module(module), function) if module.startswith("vpc.") else None
    except (ImportError, AttributeError):
        return None
