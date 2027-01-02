"""Programs that the agent starts, and what it knows of the desktop session. The agent runs from boot on, long before
somebody logs in, so its own environment never says anything about the desktop."""
import asyncio
import json
import os
import signal
import sys

from ..common.protocol import VpcError

OWN = ("GST_REGISTRY",)         # set for the agent by vpc-agent.service, and for what it starts on the desktop too


async def finished(work: asyncio.Future):
    """The result of `work`, which goes on to its end even when the caller is cancelled: a thread cannot be stopped,
    and what it holds must not be closed under it."""
    cancelled = False
    while not work.done():                  # also when it is cut a second time
        try:
            await asyncio.wait({work})
        except asyncio.CancelledError:
            cancelled = True
    if cancelled:
        raise asyncio.CancelledError
    return work.result()


async def in_thread(function, *args):
    return await finished(asyncio.ensure_future(asyncio.to_thread(function, *args)))


def _signal(proc, number: int) -> None:
    try:
        os.killpg(proc.pid, number)
    except ProcessLookupError:
        pass


async def end(proc, grace: float = 2.0) -> None:
    """The program and everything it started in its group: asked first, then made to."""
    async def both():
        _signal(proc, signal.SIGTERM)
        try:
            await asyncio.wait_for(proc.wait(), grace)
        except asyncio.TimeoutError:
            pass
        _signal(proc, signal.SIGKILL)           # also children that outlived the program itself
        await proc.wait()
    await finished(asyncio.ensure_future(both()))


async def start(argv: list[str], env: dict | None = None, **pipes) -> asyncio.subprocess.Process:
    try:
        return await asyncio.create_subprocess_exec(*argv, env=env, start_new_session=True, **pipes)
    except (FileNotFoundError, PermissionError):
        raise VpcError("not_supported", f"{os.path.basename(argv[0])} is not installed here.") from None


async def run(argv: list[str], stdin: str | bytes | None = None, timeout: float = 20,
              env: dict | None = None) -> tuple[int, str, str]:
    """(rc, out, err). Never a shell. Nothing of it is left after the timeout or when the caller is cancelled."""
    pipe = asyncio.subprocess.PIPE
    proc = await start(argv, env, stdin=asyncio.subprocess.DEVNULL if stdin is None else pipe, stdout=pipe, stderr=pipe)
    try:
        given = stdin.encode() if isinstance(stdin, str) else stdin
        out, err = await asyncio.wait_for(proc.communicate(given), timeout)
        return proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")
    except BaseException as error:
        await end(proc)             # also when the program itself is gone: a child of it may hold the pipes
        if isinstance(error, asyncio.TimeoutError):
            raise VpcError("timeout", f"{os.path.basename(argv[0])} did not answer within {timeout:g} s.") from None
        raise


async def desktop_env(extra: dict | None = None) -> dict:
    """The environment that the user's systemd gives the programs of the desktop, read each time: it changes with every
    login. Without a desktop it has no DISPLAY."""
    rc, out, _ = await run(["busctl", "--user", "--json=short", "get-property", "org.freedesktop.systemd1",
                            "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager", "Environment"],
                           timeout=5, env=_with_bus(dict(os.environ)))
    pairs = json.loads(out)["data"] if rc == 0 else []
    found = dict(pair.split("=", 1) for pair in pairs if "=" in pair)
    own = {name: os.environ[name] for name in OWN if name in os.environ}
    return _with_bus(found or dict(os.environ)) | own | (extra or {})


def _with_bus(env: dict) -> dict:
    runtime = env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={runtime}/bus")
    return env


async def desktop() -> bool:
    """Whether this user is logged in at a desktop now."""
    rc, out, _ = await run(["loginctl", "show-user", str(os.getuid()), "-p", "Display", "--value"], timeout=5)
    if rc or not out.strip():
        return False
    rc, out, _ = await run(["loginctl", "show-session", out.strip(), "-p", "Type", "-p", "State"], timeout=5)
    found = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    return rc == 0 and found.get("Type") in ("wayland", "x11", "mir") and found.get("State") != "closing"


def system(platform: str = sys.platform) -> str:
    """Which words and pages the app takes (contracts 24): `linux` or `windows`."""
    return "windows" if platform == "win32" else "linux"


def os_name() -> str:
    """`Ubuntu 26.04`"""
    try:
        with open("/etc/os-release", encoding="utf-8") as file:
            found = dict(line.rstrip().split("=", 1) for line in file if "=" in line)
    except OSError:
        return "Linux"
    return " ".join(found.get(key, "").strip('"') for key in ("NAME", "VERSION_ID")).strip() or "Linux"
