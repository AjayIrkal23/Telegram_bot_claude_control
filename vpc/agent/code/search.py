"""`code.search` (contracts 23.2): looks through the files of a project with Python's `re`, in a process of its own, because an
expression can take for ever. Started as python3 -I -B search.py <b64u of the arguments as JSON>. A line "row <json>" is a
result, the last line says how it ended."""
import faulthandler
import json
import os
import re
import signal
import stat
import sys
import time
import warnings
from collections.abc import Iterator
from pathlib import Path

if __package__ in (None, ""):            # started as a file: import from the folder that holds vpc/ and the bot's modules
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from vpc.agent.code.names import files  # noqa: E402
from vpc.common.files.jobs import parse  # noqa: E402
from vpc.common.files.paths import absolute, errors  # noqa: E402
from vpc.common.protocol import VpcError, b64u, unb64u  # noqa: E402

LIMIT = 2 * 1024 * 1024                 # of a file; more the editor does not open either
SECONDS = 20
ROWS = 1001                             # the job keeps 1,000 and says that there are more
AROUND = 300                            # characters of a line
FLUSH = 0.1


class _TimeIsUp(Exception):
    pass


def pattern(q: str, case: bool, word: bool, regex: bool) -> re.Pattern:
    flags = re.M | (0 if case else re.I)
    text = q if regex else re.escape(q)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            found = re.compile(text, flags)
            return re.compile(rf"(?<!\w)(?:{text})(?!\w)", flags) if word else found
    except (re.error, OverflowError, RecursionError) as error:
        raise VpcError("bad_args", f"This expression does not work: {error}") from None


def command(root: str, q: str, case: bool, word: bool, regex: bool, only: list[str]):
    """(argv, parse) for the job. An expression that is none is refused here, before a job begins."""
    if not q or "\n" in q:
        raise VpcError("bad_args", "Nothing to search for.")
    pattern(q, case, word, regex)
    with errors():
        os.scandir(absolute(root)).close()
    given = json.dumps([os.path.normpath(root), q, case, word, regex, only])
    return [sys.executable, "-I", "-B", __file__, b64u(given.encode())], parse


def _glob(text: str) -> str:
    """`*` stays inside a folder, `**` does not. Every other sign means itself."""
    signs = {"**": ".*", "*": "[^/]*", "?": "[^/]"}
    return "".join(signs.get(part) or re.escape(part) for part in re.split(r"(\*\*|\*|\?)", text) if part)


def wanted(only: list[str]):
    """`*.ts` a name anywhere, `src/` everything below such a folder, `src/*.ts` a path, with `!` in front: not those."""
    take, leave = [], []
    for text in filter(None, (one.strip() for one in only)):
        side, text = (leave, text[1:]) if text.startswith("!") else (take, text)
        if text := text.removeprefix("./").strip("/") + ("/" if text.endswith("/") else ""):
            side.append(re.compile(f"(?:.*/)?{_glob(text)}" + (".*" if text.endswith("/") else "(?:/.*)?"), re.S))
    return lambda name: ((not take or any(one.fullmatch(name) for one in take))
                         and not any(one.fullmatch(name) for one in leave))


def _text(path: str) -> str | None:
    """None for what is no text, too large, no plain file, or not his to read."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return None
    with open(fd, "rb") as file:
        try:
            found = os.fstat(fd)
            data = file.read(LIMIT + 1) if stat.S_ISREG(found.st_mode) and found.st_size <= LIMIT else b"\0"
        except OSError:
            return None
    if b"\0" in data or len(data) > LIMIT:
        return None
    try:
        return data.decode().replace("\r\n", "\n")
    except UnicodeDecodeError:
        return None


def _units(text: str) -> int:
    """How long the page counts it: an emoji is two."""
    return len(text) if text.isascii() else len(text.encode("utf-16-le")) // 2


def hits(text: str, looked: re.Pattern) -> Iterator[dict]:
    """The first place in each line that has one. An expression sees one line at a time, as in every editor."""
    at, counted, line = 0, 0, 1
    while at <= len(text) and (near := looked.search(text, at)):
        begin = text.rfind("\n", 0, near.start()) + 1
        end = text.find("\n", near.start())
        end = len(text) if end < 0 else end
        found = next((one for one in looked.finditer(text, begin, end) if one.end() > one.start()), None)
        if found:
            line += text.count("\n", counted, begin)
            counted = begin
            first = 0 if end - begin <= AROUND else max(0, min(found.start() - begin - AROUND // 3, end - begin - AROUND))
            shown = text[begin + first:min(end, begin + first + AROUND)]
            row = {"line": line, "col": _units(text[begin:found.start()]), "len": _units(found[0]), "text": shown}
            if first:
                row["at"] = _units(text[begin + first:found.start()])       # where the place stands in `text`
            yield row
        at = end + 1


def look(root: str, looked: re.Pattern, fits) -> str:
    """Prints the rows and answers how it ended."""
    count, read, said = 0, 0, time.monotonic()
    for name in files(root):
        if not fits(name) or (text := _text(os.path.join(root, name))) is None:
            continue
        read += 1
        for hit in hits(text, looked):
            sys.stdout.write("row " + json.dumps({"path": os.fsencode(name).decode("utf-8", "replace"), **hit}) + "\n")
            count += 1
            if count == ROWS:
                return ""
        if time.monotonic() - said > FLUSH:
            sys.stdout.flush()
            said = time.monotonic()
    return f"{read:,} files searched"


def _up(*_) -> None:
    raise _TimeIsUp


def main(argument: str) -> int:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    signal.signal(signal.SIGALRM, _up)
    signal.setitimer(signal.ITIMER_REAL, SECONDS)
    with open(os.devnull, "w") as nowhere:
        faulthandler.dump_traceback_later(SECONDS + 5, exit=True, file=nowhere)        # should `re` not listen to a signal
        os.nice(5)
        root, q, case, word, regex, only = json.loads(unb64u(argument))
        try:
            end = look(root, pattern(q, case, word, regex), wanted(only))
        except _TimeIsUp:
            end = f"Stopped after {SECONDS} seconds."
        except VpcError as error:
            print(error.msg, flush=True)
            return 1
        signal.setitimer(signal.ITIMER_REAL, 0)
        faulthandler.cancel_dump_traceback_later()
        print(end, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
