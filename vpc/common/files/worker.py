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
from vpc.common.files.paths import explain, kind, named, shown  # noqa: E402
from vpc.common.protocol import VpcError, unb64u  # noqa: E402

PRUNE = (".git", "node_modules", ".cache", ".venv", "__pycache__")
ROWS = 1001                              # the job keeps 1,000 and says that there are more


def say(line: str) -> None:
    text = "".join(c if c.isprintable() else "?" for c in shown(line))      # one line, and never a forged row
    print(f" {text}" if text.startswith("row ") else text, flush=True)


def row(data: dict) -> None:
    print("row " + json.dumps(data), flush=True)


def records(command: list[str], with_line: bool):
    """(path, "line:text" or None) from a tool's NUL separated output: a name may hold a newline."""
    with tempfile.TemporaryFile() as complaints:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=complaints)
        buffer, count = b"", 0
        try:
            while chunk := child.stdout.read1(65536):
                buffer += chunk
                while True:
                    head, found, rest = buffer.partition(b"\0")
                    line = None
                    if found and with_line:
                        line, found, rest = rest.partition(b"\n")
                    if not found:
                        break
                    buffer = rest
                    count += 1
                    yield head, line
            code = child.wait()
        finally:
            if child.poll() is None:            # enough rows, or cancelled
                child.kill()
            child.stdout.close()
            child.wait()
        complaints.seek(0)
        wrong = [t for t in complaints.read().splitlines() if b"Permission denied" not in t]
        if code not in (0, 1) and not count and wrong:      # 1: nothing found, or a folder it may not read
            raise VpcError("failed", shown(os.fsdecode(wrong[0])))


def tool(name: str) -> str | None:
    # as root only the system's programs: a user's own fd lies in a folder that the user can write
    return shutil.which(name, path="/usr/bin:/usr/sbin" if os.geteuid() == 0 else None)


def search_tool(root: str, q: str, content: bool) -> list[str]:
    if content:
        if rg := tool("rg"):
            return [rg, "--null", "--line-number", "--with-filename", "--no-heading", "--color=never", "--hidden",
                    "--no-ignore", "--fixed-strings", "--ignore-case", "--max-count=3",
                    *(f"--glob=!{p}" for p in PRUNE), "-e", q, "--", root]
        # "/." : grep would else prune a start folder that has one of those names
        return [tool("grep") or "grep", "-rIHFZin", "--devices=skip", "-m", "3",
                *(f"--exclude-dir={p}" for p in PRUNE), "-e", q, "--", os.path.join(root, ".")]
    if fd := tool("fd"):
        return [fd, "--hidden", "--no-ignore", "--fixed-strings", "--ignore-case", "--print0",
                *(f"--exclude={p}" for p in PRUNE), "--", q, root]
    pruned = [part for p in PRUNE for part in ("-o", "-name", p)][1:]
    pattern = "*" + re.sub(r"([*?\[\]\\])", r"\\\1", q) + "*"
    return [tool("find") or "find", root, "-mindepth", "1", "(", *pruned, ")", "-prune", "-o", "-iname", pattern,
            "-print0"]


def search(root: str, q: str, content: bool) -> None:
    os.stat(root)                       # a folder that is gone is an error, not an empty result
    count = 0
    for head, line in records(search_tool(root, q, content), content):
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
    command = [tool("du") or "du", "-x", "-B1", "--max-depth=1", "-0", "--", path]
    for count, (head, _) in enumerate(records(command, False), 1):
        size, _, name = head.partition(b"\t")
        row({**named("path", os.fsdecode(name)), "bytes": int(size)})
        if count >= ROWS:
            break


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
