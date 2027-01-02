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
ROOM = 2_000_000                        # letters of all rows: those of four searches go out in one message (topic `jobs`)
AROUND = 300                            # characters of a line
FLUSH = 0.1
_SWITCHES = re.compile(r"(?:\(\?[aiLmsux]+\))*")


class _TimeIsUp(Exception):
    pass


def pattern(q: str, case: bool, word: bool, regex: bool) -> re.Pattern:
    flags = 0 if case else re.I
    text = q if regex else re.escape(q)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            found = re.compile(text, flags)
            if not word:
                return found
            begin = _SWITCHES.match(text).end() if regex else 0         # "(?i)" may stand at the very beginning only
            end = "\n" if found.flags & re.X else ""                    # a comment goes on to the end of its line
            return re.compile(rf"{text[:begin]}(?<!\w)(?:{text[begin:]}{end})(?!\w)", flags)
    except (re.error, OverflowError, RecursionError) as error:
        raise VpcError("bad_args", f"This expression does not work: {error}") from None


def command(root: str, q: str, case: bool, word: bool, regex: bool, only: list[str]):
    """(argv, parse) for the job. An expression that is none is refused here, before a job begins."""
    if not q or "\n" in q:
        raise VpcError("bad_args", "The search takes one line." if q else "Nothing to search for.")
    pattern(q, case, word, regex)
    with errors():
        os.scandir(absolute(root)).close()
    given = json.dumps([os.path.normpath(root), q, case, word, regex, only])
    return [sys.executable, "-I", "-B", __file__, b64u(given.encode())], parse


def _glob(text: str) -> str:
    """`*` stays inside a folder, `**` does not, and `**/` is any folders or none. Every other sign means itself."""
    signs = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return "".join(signs.get(part) or re.escape(part) for part in re.split(r"((?:^|(?<=/))\*\*/|\*\*|\*|\?)", text) if part)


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
        if not stat.S_ISREG(os.lstat(path).st_mode):        # a pipe is not even opened: who waits at it would be woken up
            return None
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
        return data.decode("utf-8-sig").replace("\r\n", "\n")      # the page counts without the mark at the beginning
    except UnicodeDecodeError:
        return None


def _units(text: str) -> int:
    """How long the page counts it: an emoji is two."""
    return len(text) if text.isascii() else len(text.encode("utf-16-le")) // 2


def hits(text: str, looked: re.Pattern) -> Iterator[dict]:
    """The first place in each line that has one. An expression gets one line at a time, as in every editor: over the whole text
    one that looks ahead or behind would see the next line, and miss places."""
    for number, line in enumerate(text.split("\n"), 1):
        if not looked.search(line):
            continue
        if found := next((one for one in looked.finditer(line) if one.end() > one.start()), None):
            first = 0 if len(line) <= AROUND else max(0, min(found.start() - AROUND // 3, len(line) - AROUND))
            row = {"line": number, "col": _units(line[:found.start()]), "len": _units(found[0]), "text": line[first:first + AROUND]}
            if first:
                row["at"] = _units(line[first:found.start()])       # where the place stands in `text`
            yield row


def look(root: str, looked: re.Pattern, fits, plain: bool) -> str:
    """Prints the rows and answers how it ended. plain: a text and no expression, so one look says whether a file has it."""
    count, room, read, said = 0, ROOM, 0, time.monotonic()
    for name in files(root):
        if not fits(name) or (text := _text(os.path.join(root, name))) is None:
            continue
        read += 1
        for hit in hits(text, looked) if not plain or looked.search(text) else ():
            row = "row " + json.dumps({"path": os.fsencode(name).decode("utf-8", "replace"), **hit}) + "\n"
            sys.stdout.write(row)
            count, room = count + 1, room - len(row)
            if count == ROWS:
                return ""
            if room < 0:
                return f"More than these {count:,}: their names are too long to send more"
        if time.monotonic() - said > FLUSH:
            sys.stdout.flush()
            said = time.monotonic()
    return f"{read:,} {'file' if read == 1 else 'files'} searched"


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
            end = look(root, pattern(q, case, word, regex), wanted(only), not regex)
            signal.setitimer(signal.ITIMER_REAL, 0)
        except _TimeIsUp:
            end = f"Stopped after {SECONDS} seconds"        # without a full stop, as the other ends: the page puts it
        except VpcError as error:
            print(error.msg, flush=True)
            return 1
        faulthandler.cancel_dump_traceback_later()
        print(end, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
