"""The program of the unit vpc-job-<id>: /usr/bin/python3 -I -B /opt/vpc/vpc/root/jobrun.py <folder> <id>.
It reads <id>.json (argv, env), writes the output to <id>.out and, at the end, how it ended to <id>.rc, so that a job
goes on without vpc-root and is found again. It lives a little longer than its command for that."""
import json
import os
import re
import select
import signal
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):               # started as a file: import from the folder that holds vpc/
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from vpc.common.protocol import VpcError  # noqa: E402
from vpc.root.runner import ENV, program  # noqa: E402

OUTPUT_MAX = 32 << 20                       # the folder (/run) lies in memory: no command may fill it


def main(folder: Path, job_id: str) -> int:
    if not re.fullmatch(r"j[0-9a-f]{12}", job_id):
        return 2
    base = folder / job_id
    note = json.loads(base.with_suffix(".json").read_text())
    signal.signal(signal.SIGTERM, lambda *_: None)          # its command gets the signal too, and ends
    base.with_suffix(".pid").write_text(str(os.getpid()))
    left, child = OUTPUT_MAX, None
    with open(base.with_suffix(".out"), "wb", 0) as out:
        try:
            argv = note["argv"]
            # test mode: our own worker runs with the Python of the tests, never as root
            path = argv[0] if note.get("worker") and os.geteuid() != 0 else program(argv[0])
            child = subprocess.Popen([path, *argv[1:]], env={**ENV, **note["env"]}, cwd="/", stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            while True:
                over = child.poll() is not None
                if not select.select([child.stdout], [], [], 1)[0]:
                    if over:                # what it left in the background may hold its output open for ever
                        break
                    continue
                if not (data := os.read(child.stdout.fileno(), 65536)):
                    break
                out.write(data[:left])
                left -= len(data[:left])
            rc = child.wait()
        except (OSError, VpcError) as error:
            if child:
                child.kill()
            try:
                out.write(f"{getattr(error, 'msg', None) or error.strerror}\n".encode())
            except OSError:
                pass                                        # full: how it ended still has to be written
            rc = 127
    done = base.with_suffix(".tmp")
    done.write_text(str(rc if rc >= 0 else 128 - rc))
    done.replace(base.with_suffix(".rc"))
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2]))
