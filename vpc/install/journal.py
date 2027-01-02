"""The journal of a run (contracts 28.2): before each step its number, name and way back, after it the result, each
line on the disk before the next thing happens. No secret stands in it."""
import json
import os
from pathlib import Path

from .do import Do, from_json


class Journal:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _add(self, **line) -> None:
        if not self.path.parent.is_dir():
            return                                  # a removal with purge takes the folder, and the journal with it
        fd = os.open(self.path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            size = os.fstat(fd).st_size
            cut = size and os.pread(fd, 1, size - 1) != b"\n"       # the power went while a line was written
            os.write(fd, ((("\n" if cut else "") + json.dumps(line)) + "\n").encode())
            os.fsync(fd)
        finally:
            os.close(fd)

    def begin(self, kind: str, steps: int, facts: dict | None = None) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        self.path.unlink(missing_ok=True)
        self._add(t="begin", kind=kind, of=steps, facts=facts or {})

    def before(self, n: int, do: Do) -> None:
        self._add(t="before", n=n, say=do.say, back=[one.masked() for one in do.back])

    def after(self, n: int, ok: bool) -> None:
        self._add(t="after", n=n, ok=ok)

    def direction(self, way: str) -> None:
        self._add(t="direction", way=way)

    def undone(self, n: int) -> None:
        self._add(t="undone", n=n)

    def mark(self, at: str, pairs: list) -> None:
        """The marks of the exchange, which vpc-setup-boot reads after a power cut."""
        self._add(t="mark", at=at, pairs=pairs)

    def told(self) -> None:
        """The chat has heard of this broken run (rootpart --broken): once, however often the PC starts."""
        if self.path.is_file():
            self._add(t="told")

    def read(self) -> dict | None:
        try:
            text = self.path.read_text("utf-8")
        except OSError:
            return None
        found = None
        for raw in text.splitlines():
            try:
                line = json.loads(raw)
            except ValueError:
                continue                            # the line that was being written when the power went
            kind = line.get("t")
            if kind == "begin":
                found = {"kind": line["kind"], "of": line["of"], "facts": line["facts"], "at": 0, "say": "",
                         "ok": set(), "back": {}, "says": {}, "direction": "on", "undone": set()}
            elif found is None:
                continue
            elif kind == "before":
                found["at"], found["say"] = line["n"], line["say"]
                found["says"][line["n"]] = line["say"]
                found["back"][line["n"]] = [from_json(one) for one in line["back"]]
            elif kind == "after" and line["ok"]:
                found["ok"].add(line["n"])
            elif kind == "direction":
                found["direction"] = line["way"]
            elif kind == "undone":
                found["undone"].add(line["n"])
            elif kind == "reverted":                # vpc-setup-boot changed the folders back: these steps run again
                found["ok"] = {n for n in found["ok"] if n < line["from"]}
        return found

    def open(self) -> dict | None:
        """The run that has not ended, or None."""
        found = self.read()
        return {key: found[key] for key in ("kind", "at", "of", "say")} if found else None

    def done(self) -> None:
        self.path.unlink(missing_ok=True)
