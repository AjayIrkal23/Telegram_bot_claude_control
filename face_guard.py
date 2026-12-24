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
SYMBOLS = {"locked": "●", "unlocked": "○", "paused": "◐", "disarmed": "○", "setup": "◐"}


class Unreachable(Exception):
    """Daemon down, timed out, answered with an HTTP error or with something that is not JSON."""


async def call(method: str, path: str) -> dict:
    """One API call -> the JSON object; any failure is an Unreachable carrying a one-line reason."""
    if not URL:
        raise Unreachable("this PC has no Face Guard")
    try:
        async with httpx.AsyncClient(base_url=URL, timeout=TIMEOUT, headers={"X-Face-Guard": "1", "X-Face-Guard-Source": "telegram"}) as c:
            r = await c.request(method, path)
        data = r.json()
    except httpx.HTTPError as e:
        raise Unreachable(str(e) or type(e).__name__) from e
    except ValueError as e:  # body is not JSON
        raise Unreachable(f"bad response from {path}") from e
    if not isinstance(data, dict):
        raise Unreachable(f"bad response from {path}")
    if r.is_error:
        raise Unreachable(f"{data.get('error') or 'error'} (HTTP {r.status_code})")
    return data


def clock(ts: float) -> str:
    """Date and time: written his app's way, with this text where an app cannot."""
    return f'<tg-time unix="{int(ts)}" format="dt">{time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))}</tg-time>'


def status_text(st: dict) -> str:
    """HTML status block: state, reason, since (local time), paused-until, camera, seen faces."""
    state = str(st.get("state"))
    lines = [f"{SYMBOLS.get(state, '○')} <b>{html.escape(state.capitalize())}</b>"]
    if st.get("reason"):
        lines.append(f"Reason: {html.escape(str(st['reason']))}")
    if st.get("since"):
        lines.append(f"Since: {clock(st['since'])}")
    if st.get("override_until"):
        lines.append(f"Paused until: {clock(st['override_until'])}")
    lines.append(f"Camera: {html.escape(str((st.get('camera') or {}).get('status', '?')))}")
    faces = ", ".join(f"{html.escape(f.get('name') or 'unknown')} ({float(f.get('score') or 0):.2f})"
                      for f in st.get("faces") or [])
    lines.append(f"Faces: {faces or 'none'}")
    return "\n".join(lines)
