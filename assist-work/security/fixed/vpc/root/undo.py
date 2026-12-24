"""Puts back what a change with a way back did (contracts 11). Runs on its own from a systemd timer, so that it also
works when vpc-root is gone: /usr/bin/python3 -I /opt/vpc/vpc/root/undo.py <id>. vpc-root uses the same functions.

pending-<id>.json: {id, kind, what, state: armed|undone|failed, boot, checkpoint, undo: {files, run}, msg}. It exists
from before the change until Keep. Whoever wants to keep or undo holds the lock first, so only one of them happens."""
import fcntl
import json
import os
import re
import sys
import time
from contextlib import contextmanager
from pathlib import Path

if __package__ in (None, ""):               # started as a file: import from the folder that holds vpc/
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from vpc.common.protocol import VpcError  # noqa: E402
from vpc.root import store  # noqa: E402

NM = ["org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager", "org.freedesktop.NetworkManager"]
TRIES, PAUSE = 3, 2


def boot() -> str:
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def pending(folder: Path, change_id: str) -> Path:
    if not re.fullmatch(r"[a-z0-9]{1,24}", change_id):
        raise ValueError("no such change")
    return folder / f"pending-{change_id}.json"


@contextmanager
def lock(folder: Path):
    fd = os.open(folder / "undo.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def drop(path: Path) -> None:
    path.unlink(missing_ok=True)
    path.with_name(f".{path.name}.spare").unlink(missing_ok=True)


def _step(run, argv: list[str]) -> str:
    """Runs one command, again when it fails: NetworkManager may just be starting. Returns what went wrong."""
    wrong = ""
    for left in reversed(range(TRIES)):
        try:
            rc, out, err = run(argv, timeout=30)
            if rc == 0:
                return ""
            wrong = (err or out).strip().splitlines()[-1:] or [f"{argv[0]} ended with {rc}"]
            wrong = wrong[0]
        except VpcError as error:
            wrong = error.msg
        if left:
            time.sleep(PAUSE)
    return wrong[:200]


def perform(path: Path, run, again: bool = False) -> dict | None:
    """Undoes the change of this file, once; call it with the lock held. None: kept, or never made.
    again: also one that could not be undone before."""
    try:
        data = store.read(path)
    except store.Broken:
        store.Store.set_aside(path)
        return {"state": "failed", "what": "A change", "msg": "its notes cannot be read"}
    if data is None or not (data["state"] == "armed" or (again and data["state"] == "failed")):
        return data
    wrong = []
    if data["checkpoint"] and data["boot"] == boot():       # another boot has forgotten both, the point and the change
        wrong.append(_step(run, ["busctl", "call", *NM, "CheckpointRollback", "o", data["checkpoint"]]))
    left = {"files": {}, "run": []}         # only what failed is tried again later: the rest may be another one by then
    for name, file in data["undo"].get("files", {}).items():
        try:
            run.restore(name, file["b64"], file["mode"])
        except OSError as error:
            wrong.append(f"{name}: {error.strerror}")
            left["files"][name] = file
    for argv in data["undo"].get("run", []):
        if said := _step(run, argv):
            wrong.append(said)
            left["run"].append(argv)
    data["undo"] = left
    msg = "; ".join(w for w in wrong if w)
    data.update(state="failed" if msg else "undone", msg=msg)
    try:
        store.write(path, json.dumps(data).encode())
    except VpcError:
        pass                            # full disk: it is undone, and undoing it once more does no harm
    return data


def main(change_id: str) -> int:
    from vpc.root.config import load
    from vpc.root.runner import Runner
    config = load()
    with lock(config.state_dir):
        data = perform(pending(config.state_dir, change_id), Runner(config))
    return 1 if data and data["state"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
