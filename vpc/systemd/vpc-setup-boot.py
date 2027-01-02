"""/usr/local/lib/vpc-setup-boot (contracts 28.6), started by its unit before the services. A power cut between the
two marks of the exchange leaves /opt/vpc and the venv from different versions: this puts the old pair back and notes
it in the journal, so that [Go on] exchanges them again. Then it has the broken run told in the chat, by the setup
program, once the network is there. It lies outside /opt/vpc and imports nothing of it."""
import ctypes
import json
import os
import subprocess
import sys

JOURNAL = "/var/lib/vpc-setup/journal"
OURS = ("/opt/vpc", "/.local/share/vpc/venv")
# a unit of its own: this one ends before the network is there, and nothing at the start waits for the message
TELL = ("/usr/bin/systemd-run", "--no-block", "--collect", "--quiet", "--unit=vpc-setup-broken",
        "-p", "Wants=network-online.target", "-p", "After=network-online.target",
        "/usr/bin/python3", "-I", "-B", "/opt/vpc/install/rootpart.py", "--broken")
libc = ctypes.CDLL(None, use_errno=True)


def number(path):
    try:
        return os.stat(path).st_ino
    except OSError:
        return None


def exchange(one, other):
    if libc.renameat2(-100, os.fsencode(one), -100, os.fsencode(other), 2) != 0:
        raise OSError(ctypes.get_errno(), "could not exchange", one)


def pending(lines):
    """(the step that began the exchange which has no end, its pairs); (0, []) when none was cut."""
    step, found = 0, (0, [])
    for raw in lines:
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if line.get("t") == "begin":
            step, found = 0, (0, [])
        elif line.get("t") == "before":
            step = line["n"]
        elif line.get("t") == "mark":
            found = (step, line["pairs"]) if line["at"] == "exchange" else (0, [])
    return found


def revert(pair):
    file = pair["file"]
    source = file + pair["from"]
    if not file.endswith(OURS) or pair["new"] is None or number(file) != pair["new"]:
        return                                      # this one had not changed places
    if pair["old"] is None:
        os.rename(file, source)
        return
    for place in (file + ".new", file + ".before", file + ".older"):
        if number(place) == pair["old"]:
            exchange(place, file)
            if place != source:
                os.rename(place, source)
            break
    # the version before the last one, which the exchange had set aside
    if os.path.isdir(file + ".older") and not os.path.exists(file + ".before"):
        os.rename(file + ".older", file + ".before")


def main(path=JOURNAL, start=None):
    """`start`: how the message is started; None when somebody else runs this than the unit."""
    with open(path, "rb") as journal:
        text = journal.read()
    step, pairs = pending(text.decode("utf-8", "replace").splitlines())
    if step:
        for pair in pairs:
            revert(pair)
        with open(path, "ab") as journal:
            line = json.dumps({"t": "reverted", "from": step}) + "\n"
            journal.write((("" if text.endswith(b"\n") else "\n") + line).encode())
            journal.flush()
            os.fsync(journal.fileno())
    if start:
        start(TELL, check=False)                    # whether he has heard it already stands in the journal
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2], start=None if sys.argv[1:] else subprocess.run))
