"""A person at a terminal: runs a command in a terminal of its own and answers what it asks.

    typist.py SECONDS RULES.json COMMAND...

RULES is [[regex, answer], ...]. When the program has been still for a moment, the first rule whose regex is found in
what came since the last answer gives its answer. All of it is printed. Ends with the exit code of the command, or with
3 when the command has not ended after SECONDS."""
import json
import os
import pty
import re
import select
import signal
import sys
import time

limit, rules = float(sys.argv[1]), json.load(open(sys.argv[2], encoding="utf-8"))
pid, terminal = pty.fork()
if pid == 0:
    os.execvp(sys.argv[3], sys.argv[3:])
seen, end = "", time.monotonic() + limit
while True:
    if time.monotonic() > end:
        os.kill(pid, signal.SIGKILL)
        print("\n[the typist: it did not end]")
        sys.exit(3)
    if select.select([terminal], [], [], 0.7)[0]:
        try:
            piece = os.read(terminal, 4096)
        except OSError:                     # the program has closed its terminal
            break
        if not piece:
            break
        text = piece.decode(errors="replace").replace("\r", "")
        sys.stdout.write(text)
        sys.stdout.flush()
        seen += text
        continue
    answer = next((answer for pattern, answer in rules if re.search(pattern, seen)), None)
    if answer is not None:                  # still: it waits for him
        os.write(terminal, f"{answer}\n".encode())
        seen = ""
sys.exit(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]))
