"""Face Guard on this PC, through the bot's own client (`face_guard.py`): what it sees, lock and unlock. The agent core
locks it again when he leaves (contracts 7), also without a browser."""
import face_guard

from ..context import VpcError
from . import probe

UNIT = "face-guard.service"


async def _call(method: str, path: str) -> dict:
    try:
        return await face_guard.call(method, path)
    except face_guard.Unreachable as error:
        raise VpcError("failed", f"Face Guard does not answer: {str(error)[:120]}") from None


async def topic(ctx, args: dict) -> dict:
    found = await _call("GET", "/api/status")
    faces = [{"name": one.get("name") or "unknown", "score": one.get("score") or 0}
             for one in found.get("faces") or []]
    return {"state": found.get("state"), "reason": found.get("reason"), "since": found.get("since"),
            "paused_until": found.get("override_until"), "camera": (found.get("camera") or {}).get("status"),
            "faces": faces}


async def lock(ctx, args: dict) -> None:
    await _call("POST", "/api/lock")


async def unlock(ctx, args: dict) -> dict:
    """`changed` only when it was locked before: only then does the core lock again when he leaves."""
    before = (await _call("GET", "/api/status")).get("state")
    answer = await _call("POST", "/api/unlock")
    return {"changed": before == "locked", "until": answer.get("override_until")}


async def present(ctx) -> bool:
    """Whether this PC has Face Guard: its service is installed, or it answers. The unit is asked first, because `caps`
    has 3 s and a daemon that hangs would take all of them."""
    if not face_guard.URL:
        return False
    if await probe.unit_enabled(ctx, UNIT) == "enabled":
        return True
    try:
        await face_guard.call("GET", "/api/status")
        return True
    except face_guard.Unreachable:
        return False
