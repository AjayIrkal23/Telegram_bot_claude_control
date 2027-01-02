"""The cameras and one picture of one (ui-settings.md 2). The picture is sent once and kept nowhere: not on the disk,
not in a log, not in a temporary file. Each one leaves the audit line `camera`."""
import asyncio
import base64
import fcntl
import os
import struct

import face_guard
import httpx

from .. import env as programs
from ..context import VpcError

DEV = "/dev"
BY_ID = "/dev/v4l/by-id"
# face-guard holds its camera all the time, so ffmpeg could not open it: it is asked for its own frame first, at the
# address that the rest of the app asks it at (empty: this PC has none)
FACE_GUARD = f"{face_guard.URL.rstrip('/')}/api/snapshot.jpg?raw=1" if face_guard.URL else ""
QUERYCAP = 0x80685600                   # VIDIOC_QUERYCAP, its struct v4l2_capability has 104 bytes
CAPTURE, DEVICE_CAPS = 0x00000001, 0x80000000
JPEG = b"\xff\xd8"
LARGEST = 4 * 1024 * 1024
_ONE = asyncio.Lock()                   # a camera serves one program: a second picture waits for the first


def describe(fd: int) -> tuple[str, int]:
    """(name, capabilities of this node) of an open video device."""
    answer = bytearray(104)
    fcntl.ioctl(fd, QUERYCAP, answer)
    card = answer[16:48].split(b"\0")[0].decode("utf-8", "replace")
    caps, own = struct.unpack_from("<II", answer, 84)
    return card, own if caps & DEVICE_CAPS else caps


def _ask(path: str) -> tuple[str, int] | None:
    """Opening a camera and asking what it is takes no picture."""
    try:
        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        return describe(fd)
    except OSError:
        return None
    finally:
        os.close(fd)


def devices() -> list[dict]:
    """Every node that takes pictures (a camera also has a node for its data about them, which is left out). The id is
    the name under /dev/v4l/by-id, which stays when the numbers change."""
    ids = {}
    try:
        for name in sorted(os.listdir(BY_ID)):
            ids.setdefault(os.path.realpath(os.path.join(BY_ID, name)), name)
    except OSError:
        pass
    found = []
    try:
        nodes = sorted(n for n in os.listdir(DEV) if n.startswith("video") and n[5:].isdigit())
    except OSError:
        nodes = []
    for node in nodes:
        path = os.path.realpath(os.path.join(DEV, node))
        answer = _ask(path)
        if answer and answer[1] & CAPTURE:
            ident = ids.get(path, node)
            found.append({"id": ident if len(ident) <= 100 else node, "name": answer[0], "path": path})   # str(100)
    return found


async def cameras(ctx, args: dict) -> dict:
    return {"rows": [{"id": c["id"], "name": c["name"]} for c in await programs.in_thread(devices)]}


async def _from_face_guard() -> bytes | None:
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            answer = await client.get(FACE_GUARD, headers={"X-Face-Guard": "1"})
        return answer.content if answer.status_code == 200 else None
    except httpx.HTTPError:
        return None


async def grab(argv: list[str]) -> bytes:
    """A program whose output is the picture: bytes, so not ctx.run, which gives text."""
    proc = await programs.start(argv, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                stderr=asyncio.subprocess.DEVNULL)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), 15)
    except BaseException as error:
        await programs.end(proc)
        if isinstance(error, asyncio.TimeoutError):
            raise VpcError("timeout", "The camera did not give a picture.") from None
        raise
    return out if proc.returncode == 0 else b""


def _ffmpeg(path: str, mjpeg: bool) -> list[str]:
    # -ss after -i: the first second is dark while the camera sets its exposure
    wanted = ["-input_format", "mjpeg"] if mjpeg else []
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "v4l2", *wanted, "-i", path, "-ss", "1",
            "-frames:v", "1", "-q:v", "4", "-f", "mjpeg", "pipe:1"]     # without -q:v ffmpeg's one frame is blurred


async def snapshot(ctx, args: dict) -> dict:
    found = await programs.in_thread(devices)
    camera = next((c for c in found if c["id"] == args["id"]), None)
    if not camera:
        raise VpcError("not_found", "That camera is not there any more.")
    async with _ONE:
        picture = await _from_face_guard() if FACE_GUARD and camera == found[0] else None   # it watches the first one
        if not (picture or b"").startswith(JPEG):          # something else may answer on its port
            picture = await grab(_ffmpeg(camera["path"], True)) or await grab(_ffmpeg(camera["path"], False))
    if not picture.startswith(JPEG) or len(picture) > LARGEST:
        raise VpcError("failed", "The camera gave no picture. Another program may be using it.")
    await ctx.root.log("camera", {"id": camera["id"]})
    return {"jpeg": base64.urlsafe_b64encode(picture).decode().rstrip("=")}
