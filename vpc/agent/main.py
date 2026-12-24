"""The program vpc-agent: `python main.py`, a service of the user (contracts 2)."""
import asyncio
import fcntl
import logging
import os
import signal
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if __package__ in (None, ""):            # started as a file: import from the folder that holds vpc/, not from this one
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from vpc.agent import config as settings  # noqa: E402
from vpc.agent.app import App  # noqa: E402
from vpc.agent.areas import Areas  # noqa: E402
from vpc.agent.watchdog import Systemd  # noqa: E402

log = logging.getLogger("vpc.agent")


def _alone(run_dir: str) -> int:
    """A second agent would take the sockets away from the first."""
    os.makedirs(run_dir, 0o700, exist_ok=True)
    fd = os.open(os.path.join(run_dir, "agent.lock"), os.O_CREAT | os.O_RDWR | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("vpc-agent runs already")
    return fd


async def run(config: dict) -> None:
    loop, ended = asyncio.get_running_loop(), asyncio.Event()
    # file work and downloads wait in threads; asyncio's own number follows the processor and can be small
    loop.set_default_executor(ThreadPoolExecutor(32, "vpc"))
    for number in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(number, ended.set)
    systemd, app = Systemd(), App(config, Areas())
    await app.start()
    systemd.say("READY=1")
    app.spawn(systemd.alive())
    log.info("vpc-agent of %s runs with the areas %s", app.pc, ", ".join(app.areas.modules))
    await ended.wait()
    await asyncio.wait_for(app.stop(), 20)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    config = settings.complete(settings.load())
    lock = _alone(config["run_dir"])
    try:
        asyncio.run(run(config))
    finally:
        os.close(lock)


if __name__ == "__main__":
    main()
