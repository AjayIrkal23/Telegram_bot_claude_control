"""(argv, parse) for the jobs of files.search, du, copy and move. parse(line) gives a row, or None for a progress
line. The process is worker.py; its arguments are b64u, so that any name passes through systemd-run."""
import json
import os
import sys
from pathlib import Path

from ..protocol import VpcError, b64u
from .paths import absolute

WORKER = Path(__file__).with_name("worker.py")


def parse(line: str) -> dict | None:
    return json.loads(line[4:]) if line.startswith("row ") else None


def _command(what: str, *values: str):
    return [sys.executable, "-I", "-B", str(WORKER), what, *(b64u(os.fsencode(v)) for v in values)], parse


def search_command(root: str, q: str, content: bool = False):
    if not q or "\0" in q:
        raise VpcError("bad_args", "Nothing to search for.")
    return _command("search", absolute(root), q, "1" if content else "")


def du_command(path: str):
    return _command("du", absolute(path))


def copy_command(items: list[str], dest: str, move: bool = False, overwrite: bool = False):
    if not items or not all(os.path.normpath(absolute(item)).rstrip("/") for item in items):
        raise VpcError("refused", "Nothing to copy, or the whole disk.")
    return _command("move" if move else "copy", absolute(dest), "1" if overwrite else "", *items)
