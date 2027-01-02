"""The process behind a file job, run as the user or as root: python3 -I -B worker.py <what> <b64u arguments>.
A line "row <json>" is a result, every other line is the job's progress; the last one says why it failed."""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

if __package__ in (None, ""):            # started as a file: import from the folder that holds vpc/
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from vpc.common.files import transfer  # noqa: E402
from vpc.common.files.names import JOINERS  # noqa: E402
from vpc.common.files.paths import explain, kind, named, shown  # noqa: E402
from vpc.common.protocol import VpcError, unb64u  # noqa: E402

PRUNE = (".git", "node_modules", ".cache", ".venv", "__pycache__")
NO_DISK = ("dev", "proc", "run", "sys")  # in "/": grep on /proc/kmsg would wait for ever
ROWS = 1001                              # the job keeps 1,000 and says that there are more
LINE = 4096                              # of a matching line: a row shows 200 characters, and a file may be one line
# what rg writes among its results, with no NUL after it, about a file that turns out to be binary after a match
_NOTE = re.compile(rb"\A(?:.*?: (?:WARNING: stopped searching binary file|binary file matches)[^\n]*\n)+", re.S)


def say(line: str) -> None:
    # one line, and never a forged row; without the joiners a Kannada name or an emoji falls apart
    text = "".join(c if c.isprintable() or c in JOINERS else "?" for c in shown(line))
    print(f" {text}" if text.startswith("row ") else text, flush=True)


def row(data: dict) -> None:
    print("row " + json.dumps(data), flush=True)


def _split(out, with_line: bool):
    buffer, cut = b"", None             # cut: a record whose line is too long; the rest of the line is thrown away
    while chunk := out.read1(65536):
        if cut:
            _, found, chunk = chunk.partition(b"\n")
            if not found:
                continue
            yield cut
            cut = None
        buffer += chunk
        while True:
            head, found, rest = buffer.partition(b"\0")
            line = None
            if found and with_line:
                head = _NOTE.sub(b"", head)
                line, found, rest = rest.partition(b"\n")
                if not found and len(line) > LINE:
                    cut, buffer = (head, line[:LINE]), b""
            if not found:
                break
            buffer = rest
            yield head, line and line[:LINE]
    if cut:
        yield cut


def records(command: list[str], with_line: bool, env: dict | None = None):
    """(path, "line:text" or None) from a tool's NUL separated output: a name may hold a newline."""
    with tempfile.TemporaryFile() as complaints:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=complaints, env=env)
        count = 0
        try:
            for record in _split(child.stdout, with_line):
                count += 1
                yield record
            code = child.wait()
        finally:
            if child.poll() is None:            # enough rows, or cancelled
                child.kill()
            child.stdout.close()
            child.wait()
        complaints.seek(0)
        wrong = [t for t in complaints.read().splitlines() if b"Permission denied" not in t]
        if code and not count and wrong:        # grep and rg say nothing when they only found nothing
            raise VpcError("failed", shown(os.fsdecode(wrong[0])))


def tool(name: str) -> str | None:
    # as root only the system's programs: a user's own fd lies in a folder that the user can write
    return shutil.which(name, path="/usr/bin:/usr/sbin" if os.geteuid() == 0 else None)


def search_tool(root: str, q: str, content: bool) -> list[str]:
    whole = os.path.realpath(root) == "/"           # then what is no disk stays out
    # "/.": a linked folder is entered, and grep does not prune a start folder that has one of the pruned names
    start = "/" if whole else os.path.join(root, ".")
    if content:
        starts = [start]
        if whole:           # grep on /proc/kmsg would wait for ever; the links lead to what is searched anyway
            starts = [f"/{n}" for n in sorted(os.listdir("/")) if n not in NO_DISK and not os.path.islink(f"/{n}")]
        if rg := tool("rg"):
            return [rg, "--null", "--line-number", "--with-filename", "--no-heading", "--color=never", "--hidden",
                    "--no-ignore", "--fixed-strings", "--ignore-case", "--max-count=3",
                    *(f"--glob=!{p}" for p in PRUNE), "-e", q, "--", *starts]
        return [tool("grep") or "grep", "-rIHFZin", "--devices=skip", "-m", "3",
                *(f"--exclude-dir={p}" for p in PRUNE), "-e", q, "--", *starts]
    skip = [f"/{n}" for n in NO_DISK] if whole else []
    if fd := tool("fd") or tool("fdfind"):          # Ubuntu's package calls it fdfind
        return [fd, "--hidden", "--no-ignore", "--fixed-strings", "--ignore-case", "--print0",
                *(f"--exclude={p}" for p in (*PRUNE, *skip)), "--", q, start]
    pruned = [part for p in PRUNE for part in ("-o", "-name", p)] + [part for p in skip for part in ("-o", "-path", p)]
    pattern = "*" + re.sub(r"([*?\[\]\\])", r"\\\1", q) + "*"
    return [tool("find") or "find", start, "-mindepth", "1", "(", *pruned[1:], ")", "-prune", "-o", "-iname", pattern,
            "-print0"]


def search(root: str, q: str, content: bool) -> None:
    os.stat(root)                       # a folder that is gone is an error, not an empty result
    count = 0
    # grep takes a file that is no UTF-8 for binary and leaves it out without a word, rg does not; in C every byte is a
    # letter, but only a plain word is then found in capitals too
    env = {**os.environ, "LC_ALL": "C"} if content and q.isascii() else None
    for head, line in records(search_tool(root, q, content), content, env):
        path = os.path.normpath(os.fsdecode(head))
        try:
            found = os.lstat(path)
        except OSError:
            continue
        data = {**named("path", path), "type": kind(found.st_mode), "size": found.st_size, "mtime": int(found.st_mtime)}
        if line is not None:
            number, _, text = line.partition(b":")
            data.update(line=int(number), text=text.decode("utf-8", "replace").strip()[:200])
        row(data)
        count += 1
        if count >= ROWS:
            break


def du(path: str) -> None:
    os.stat(path)
    command = [tool("du") or "du", "-x", "-D", "-B1", "--max-depth=1", "-0", "--", path]       # -D: a linked folder
    def size_row(head: bytes) -> None:
        size, _, name = head.partition(b"\t")
        row({**named("path", os.fsdecode(name)), "bytes": int(size)})

    last = over = None          # du writes the folder itself last, and its size must be among the rows that are kept
    count = 0
    for head, _ in records(command, False):
        if last:
            if count < ROWS - 2:            # leaves the folder's own row a place among the 1,000
                size_row(last)
                count += 1
            else:
                over = last
        last = head
    for head in (last, over):               # `over`: one row too many tells the job that there are more
        if head:
            size_row(head)


def main(argv: list[str]) -> int:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))       # cancel: the half written file goes
    what, *rest = argv
    args = [os.fsdecode(unb64u(a)) for a in rest]
    try:
        if what == "du":
            du(args[0])
        elif what == "search":
            search(args[0], args[1], bool(args[2]))
        else:
            transfer.run(args[2:], args[0], what == "move", bool(args[1]), say)
    except VpcError as error:
        say(error.msg)
        return 1
    except OSError as error:
        named_file = isinstance(error.filename, (str, bytes))       # else a file descriptor or nothing
        which = f" ({os.path.basename(os.fsdecode(error.filename))})" if named_file else ""
        say(explain(error).msg + which)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
