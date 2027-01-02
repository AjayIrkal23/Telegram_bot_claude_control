"""Puts back what a change with a way back did (contracts 11). Runs on its own from a systemd timer, so that it also
works when vpc-root is gone: /usr/bin/python3 -I /opt/vpc/vpc/root/undo.py <id>. vpc-root uses the same functions.

pending-<id>.json: {id, kind, what, state: armed|undone|failed, boot, checkpoint, undo: {files, run}, msg}. It exists
from before the change until Keep. Whoever wants to keep or undo holds the lock first, so only one of them happens.
In the state `failed` it holds only the steps that failed; the next start tries them once more."""
import fcntl
import hashlib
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
from vpc.root.verbs import nmcli  # noqa: E402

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
            wrong = nmcli.why(err or out, f"{argv[0]} ended with {rc}")
        except VpcError as error:
            wrong = error.msg
        except OSError as error:            # it could not even start: the other steps still have to run
            wrong = error.strerror or type(error).__name__
        if left:
            time.sleep(PAUSE)
    return wrong[:200]


def _now(name: str) -> str | None:
    """What stands in a file now, to see later whether somebody has written it since."""
    try:
        return hashlib.sha256(Path(name).read_bytes()).hexdigest()
    except OSError:
        return None


def nothing_left(data: dict) -> bool:
    return not any(data["undo"].values())


def stays(data: dict | None) -> bool:
    """Whether the note of a change that perform() has undone is kept: steps have failed, and the next start tries
    them once more."""
    return bool(data) and data["state"] == "failed" and not nothing_left(data) and not data.get("unsaved")


def _put_back(undo: dict, run, wrong: list[str]) -> dict:
    """Runs the steps and returns those that failed. What went well is not kept: done again days later it would go over
    what he has changed since. While a file is not back, the commands stay too, because they are what loads it."""
    files, commands = {}, []
    for name, file in undo.get("files", {}).items():
        try:
            run.restore(name, file["b64"], file["mode"])
        except OSError as error:
            wrong.append(f"{name}: {error.strerror}")
            files[name] = {**file, "seen": _now(name)}
    for argv in undo.get("run", []):
        said = _step(run, argv)
        wrong.append(said)
        if said or files:
            commands.append(argv)
    return {"files": files, "run": commands}


def perform(path: Path, run, again: bool = False) -> dict | None:
    """Undoes the change of this file, once; call it with the lock held. None: kept, or never made.
    again: also what could not be undone before."""
    try:
        data = store.read(path)
        if data is not None and not {"what", "state", "boot", "checkpoint", "undo"} <= set(data):
            raise store.Broken(path.name)
    except store.Broken:
        store.Store.set_aside(path)
        return {"state": "failed", "what": "A change", "msg": "its notes cannot be read", "undo": {}}
    if data is None or not (data["state"] == "armed" or (again and data["state"] == "failed")):
        return data
    wrong: list[str] = []
    if data["checkpoint"] and data["boot"] == boot():       # another boot has forgotten both, the point and the change
        wrong.append(_step(run, ["busctl", "call", *NM, "CheckpointRollback", "o", data["checkpoint"]]))
    if data["state"] == "failed":
        data["undo"]["files"] = {name: file for name, file in data["undo"]["files"].items()
                                 if _now(name) == file["seen"]}     # written since: it is no longer ours to put back
        if nothing_left(data):
            drop(path)
            return None
    left = _put_back(data["undo"], run, wrong)
    msg = "; ".join(w for w in wrong if w)
    # the point is used once: NetworkManager itself ends it after 90 s, and later it would take the port back too far
    data.update(state="failed" if msg else "undone", msg=msg, undo=left, checkpoint="")
    try:
        store.write(path, json.dumps(data).encode())
    except VpcError:                    # full disk. The timer leaves the old notes, so that vpc-root does it once more
        data["unsaved"] = True          # and can tell him; then they have to go, because they name every step
    return data


# what a step is about: whether a newer change makes it worthless

EVERY_PORT = "port:*"


def about_file(name: str) -> set[str]:
    return {name, "ufw"} if name.startswith("/etc/ufw/") else {name}


def about(argv: list[str]) -> set[str]:
    """The connections (by UUID), ports and programs that a command of a way back has to do with. Rather one too many:
    a step that is dropped was told to him, one that is not could undo what he has kept."""
    names = [os.path.basename(word) for word in argv]
    if "putback.py" in names:           # verbs/putback.py says what its words mean
        word, *rest = argv[names.index("putback.py") + 1:]
        found = {name for name in rest if name not in ("-", "up", "down")}
        if word in ("port", "again"):
            return found - {rest[0]} | {f"port:{rest[0]}"}
        return found | {"radio": {EVERY_PORT}, "vpn": {"vpn"}}.get(word, set())
    if names[0] == "warp-cli":
        return {"vpn"}                  # like every VPN it takes the whole way out
    if names[0] != "nmcli":
        return {names[0]}
    found = {after for word, after in zip(argv, argv[1:], strict=False) if word == "uuid"}
    return found if found and "up" not in argv else found | {EVERY_PORT}


def everything(undo: dict) -> set[str]:
    """What the way back of a change is about, and so the change."""
    return set().union(*map(about_file, undo.get("files", {})), *map(about, undo.get("run", [])))


def _same(one: set[str], other: set[str]) -> bool:
    def ports(names: set[str]) -> bool:
        return any(name.startswith("port:") for name in names)
    return bool(one & other) or (EVERY_PORT in one and ports(other)) or (EVERY_PORT in other and ports(one))


def outdate(path: Path, newer: set[str]) -> None:
    """Takes out of a way back that failed what a newer change is about; call it with the lock held."""
    try:
        data = store.read(path)
    except store.Broken:
        return
    if data and data["state"] == "failed":
        undo = data["undo"]
        left = {"files": {name: file for name, file in undo["files"].items() if not _same(about_file(name), newer)},
                "run": [argv for argv in undo["run"] if not _same(about(argv), newer)]}
        if left == undo:
            return
        try:
            if any(left.values()):
                return store.write(path, json.dumps({**data, "undo": left}).encode())
        except VpcError:
            pass                        # full disk: rather lose the older step than go over the newer change
        drop(path)


def main(change_id: str) -> int:
    from vpc.root.config import load
    from vpc.root.runner import Runner
    config = load()
    with lock(config.state_dir):
        data = perform(pending(config.state_dir, change_id), Runner(config))
    return 1 if data and data["state"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
