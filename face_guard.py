"""Client for the face-guard daemon's localhost HTTP API (lock/unlock/status) + the status text.

Env (see .env.example): FACE_GUARD_URL. Every request sends `X-Face-Guard: 1` (the daemon refuses
non-GET requests without it) and runs on httpx.AsyncClient, so it never blocks the bot's event loop.
"""
from __future__ import annotations

import html
import os
import time

import httpx

URL = os.environ.get("FACE_GUARD_URL", "http://127.0.0.1:8765")
TIMEOUT = 5.0
FACES = 10   # that many are named on the page
SAID = 200   # characters of a reason that the daemon gives: the page has to fit into one message
SYMBOLS = {"locked": "●", "unlocked": "○", "paused": "◐", "disarmed": "○", "setup": "◐"}


class Unreachable(Exception):
    """Daemon down, timed out, answered with an HTTP error or with something that is not JSON."""


async def call(method: str, path: str) -> dict:
    """One API call -> the JSON object; any failure is an Unreachable carrying a one-line reason."""
    if not URL:
        raise Unreachable("this PC has no Face Guard")
    try:
        # trust_env off: the daemon is on this PC, and a proxy of the environment is never the way to it
        async with httpx.AsyncClient(base_url=URL, timeout=TIMEOUT, trust_env=False,
                                     headers={"X-Face-Guard": "1", "X-Face-Guard-Source": "telegram"}) as c:
            r = await c.request(method, path)
        data = r.json()
    except httpx.TimeoutException as e:
        raise Unreachable(f"no answer within {TIMEOUT:g} s") from e
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise Unreachable(str(e)[:SAID] or type(e).__name__) from e
    except ValueError as e:  # body is not JSON
        raise Unreachable(f"bad response from {path}") from e
    if not isinstance(data, dict):
        raise Unreachable(f"bad response from {path}")
    if r.is_error:
        raise Unreachable(f"{str(data.get('error') or 'error')[:SAID]} (HTTP {r.status_code})")
    return data


def clock(ts) -> str:
    """Date and time: written his app's way, with this text where an app cannot."""
    try:
        written = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts)))
    except (TypeError, ValueError, OverflowError, OSError):
        return "unknown"
    return f'<tg-time unix="{int(float(ts))}" format="dt">{written}</tg-time>'


def _face(face: dict) -> str:
    try:
        score = float(face.get("score") or 0)
    except (TypeError, ValueError):
        score = 0.0
    return f"{html.escape(str(face.get('name') or 'unknown')[:40])} ({score:.2f})"


def status_text(st: dict) -> str:
    """HTML status block: state, reason, since (local time), paused-until, camera, seen faces. What the daemon says
    wrongly is left out or cut: the page has to come, and to fit into one message."""
    state = str(st.get("state"))[:40]
    lines = [f"{SYMBOLS.get(state, '○')} <b>{html.escape(state.capitalize())}</b>"]
    if st.get("reason"):
        lines.append(f"Reason: {html.escape(str(st['reason'])[:200])}")
    if st.get("since"):
        lines.append(f"Since: {clock(st['since'])}")
    if st.get("override_until"):
        lines.append(f"Paused until: {clock(st['override_until'])}")
    camera = st.get("camera")
    lines.append(f"Camera: {html.escape(str(camera.get('status', '?') if isinstance(camera, dict) else '?')[:40])}")
    faces = [f for f in st["faces"] if isinstance(f, dict)] if isinstance(st.get("faces"), list) else []
    more = f" and {len(faces) - FACES} more" if len(faces) > FACES else ""
    lines.append(f"Faces: {', '.join(map(_face, faces[:FACES])) or 'none'}{more}")
    return "\n".join(lines)
