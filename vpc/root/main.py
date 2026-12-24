"""vpc-root, the root service: /usr/bin/python3 -I -B /opt/vpc/vpc/root/main.py (unit vpc-root)."""
import asyncio
import fcntl
import hashlib
import os
import signal
import sys
from pathlib import Path

if __package__ in (None, ""):               # started as a file: import from the folder that holds vpc/
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from vpc.common.protocol import VpcError  # noqa: E402
from vpc.root import config as settings  # noqa: E402
from vpc.root.audit import journal  # noqa: E402
from vpc.root.context import Core  # noqa: E402
from vpc.root.server import Server  # noqa: E402


def code_hash(folder: Path) -> str:
    """Over every file below the folder, its name and its bytes. Compiled files do not count."""
    total = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if "__pycache__" in path.parts or (path.is_dir() and not path.is_symlink()):
            continue
        if path.is_symlink():
            content = os.fsencode(os.readlink(path))
        elif path.is_file():
            content = path.read_bytes()
        else:
            continue
        total.update(hashlib.sha256(os.fsencode(path.relative_to(folder))).digest() + hashlib.sha256(content).digest())
    return total.hexdigest()


async def compare_code(core: Core, folder: Path) -> None:
    """Tells him when what runs here is not what ran the last time."""
    found = await asyncio.get_running_loop().run_in_executor(None, code_hash, folder)
    before = core.store.state["code"]
    if found != before:
        core.store.edit_quietly("state", lambda new: new.update(code=found))
        if before:
            core.audit.write("start", {"code": "changed"})
            core.notices.code_changed()


async def take_back(core: Core) -> None:
    """What was changed and not kept before this start (contracts 11)."""
    try:
        undone = await asyncio.get_running_loop().run_in_executor(None, core.changes.way.recover)
    finally:
        core.changes.ready = True
    for found in undone:
        stuck = {"msg": found["msg"], "code": "failed"} if found["msg"] else {}
        core.audit.write("change_reverted", {"what": found["what"], "why": "the service was started again", **stuck})
        if stuck or found.get("kind") != "timed":           # "off for 5 minutes" was to come back anyway
            core.notices.reverted(found["what"], bool(stuck))


def alone(folder: Path) -> int:
    """Holds the notes for this process: a second vpc-root beside it would count wrong PINs in its own memory."""
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    held = os.open(folder / "lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(held)
        raise ValueError("another vpc-root is running") from None
    return held


async def start(config: settings.Config) -> tuple[Core, Server]:
    held = alone(config.state_dir)
    core = Core(config)
    core.held = held
    await core.set_up()
    core.audit.write("start", {"broken": ", ".join(core.store.broken)} if core.store.broken else {})
    if core.store.broken:
        core.notices.damaged(core.store.broken)
    core.devices.end_guests()
    server = Server(core)
    await server.start()
    core.spawn(take_back(core))
    core.spawn(core.notices.work())
    core.spawn(core.tick())
    if config.code:
        core.spawn(compare_code(core, config.code))
    return core, server


async def serve() -> None:
    done = asyncio.Event()
    for number in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(number, done.set)
    _, server = await start(settings.load())
    await done.wait()
    await server.close()


def main() -> int:
    try:
        asyncio.run(serve())
    except (OSError, ValueError, KeyError, VpcError) as error:
        journal(f"vpc-root cannot start: {type(error).__name__}: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
