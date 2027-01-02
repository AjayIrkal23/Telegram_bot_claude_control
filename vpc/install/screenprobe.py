"""The line "The screen can be shown." (contracts 14.4): the child that makes the picture is started as the user, only
looking, one picture is awaited, and its input is closed. Nothing is kept."""
import json
import os
import select
import subprocess
import tempfile
import time

from vpc.screen.monitors import from_mutter, from_xrandr

SIGN_OUT = "The screen part starts after you sign out and in once."
DESKTOP = ["busctl", "--user", "--json=short", "get-property", "org.freedesktop.systemd1", "/org/freedesktop/systemd1",
           "org.freedesktop.systemd1.Manager", "Environment"]
MUTTER = ["busctl", "--user", "--json=short", "call", "org.gnome.Mutter.DisplayConfig",
          "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig", "GetCurrentState"]
PASSED = ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP")


def screen(probes) -> tuple[str, str]:
    """(state, why); `probes` gives `sh`, `as_user`, `popen` and `root`."""
    found = probes.sh(probes.as_user(DESKTOP))
    try:
        env = dict(one.split("=", 1) for one in json.loads(found.stdout)["data"] if "=" in one)
    except (ValueError, KeyError, TypeError):
        env = {}
    x11 = (env.get("XDG_SESSION_TYPE") or ("wayland" if env.get("WAYLAND_DISPLAY") else "x11")) == "x11"
    if not env or (x11 and not env.get("DISPLAY")):
        return "waits", SIGN_OUT
    passed = [f"{key}={value}" for key, value in env.items() if key in PASSED]
    monitors = _monitors(probes, x11, passed)
    if not monitors:
        return "waits", SIGN_OUT
    first = next((one for one in monitors if one["primary"]), monitors[0])
    config = {"backend": "x11" if x11 else "mutter", "monitor": first["id"], "codecs": ["jpeg"], "maxw": 640,
              "fps": 5, "kbit": 500, "audio": False, "view_only": True, "notice": False, "hold": False,
              "captured": None, "rtc": False}
    argv = probes.as_user(["env", "NO_AT_BRIDGE=1", "CUDA_DEVICE_ORDER=PCI_BUS_ID", *passed, "/usr/bin/python3",
                           "-I", "-B", str(probes.root / "opt/vpc/vpc/screen/main.py")])
    return picture(probes, argv, config)


def _monitors(probes, x11: bool, passed: list[str]) -> list[dict]:
    if x11:
        return from_xrandr(probes.sh(probes.as_user(["env", *passed, "xrandr", "--listmonitors"])).stdout)
    try:
        return from_mutter(json.loads(probes.sh(probes.as_user(MUTTER)).stdout)["data"])
    except (ValueError, KeyError, TypeError, IndexError):
        return []


def picture(probes, argv: list, config: dict, seconds: float = 10) -> tuple[str, str]:
    with tempfile.TemporaryFile() as said:
        try:
            child = probes.popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=said)
        except OSError:
            return "fails", "The screen part could not be started."
        try:
            child.stdin.write((json.dumps(config) + "\n").encode())
            child.stdin.flush()
            seen = _video_within(child.stdout, seconds)
        except OSError:
            seen = False
        finally:
            _close(child)
        if seen:
            return "works", ""
        said.seek(0)
        lines = said.read(4096).decode("utf-8", "replace").strip().splitlines()
    return "fails", (lines[-1] if lines else "No picture came within 10 seconds.")[:200]


def _video_within(stream, seconds: float) -> bool:
    """Frames are [length u32][type u8][payload], the length is of the payload (screen/frames.py); type 1 is video."""
    until, rest = time.monotonic() + seconds, b""
    while (left := until - time.monotonic()) > 0:
        if not select.select([stream], [], [], left)[0]:
            continue
        piece = os.read(stream.fileno(), 1 << 16)
        if not piece:
            return False
        rest += piece
        while len(rest) >= 5:
            length = int.from_bytes(rest[:4], "big")
            if rest[4] == 1:
                return True
            if len(rest) < 5 + length:
                break
            rest = rest[5 + length:]
    return False


def _close(child) -> None:
    """Its input ends, and it ends itself; a child that does not is ended."""
    try:
        child.stdin.close()
        child.wait(5)
    except (OSError, subprocess.TimeoutExpired):
        child.kill()
        child.wait(5)
    child.stdout.close()
