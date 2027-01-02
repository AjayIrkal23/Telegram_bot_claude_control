"""The ops of vpc-root's socket (contracts 8). What the agent sends is a stranger's text: every field is looked at for
its kind and length here, and for its meaning where it is used."""
import asyncio
import hashlib
import json
import re

from vpc.common import registry
from vpc.common.protocol import VpcError, b64u

from . import bottoken
from .admin import ADMIN, ROOT
from .auth import invite, peers

AGENT_EVENTS = {"use", "change_kept", "change_reverted", "screen_open", "screen_close", "listen", "camera",
                "talk_open", "talk_close", "join_try"}
_WHO = {"addr": "str(64)", "origin": "str(200)"}


def fields(given: dict, spec: dict[str, str]) -> dict:
    """The fields of spec out of a request, each of its kind; what is not in spec is left behind."""
    out = {}
    for name, kind in spec.items():
        value, optional = given.get(name), kind.endswith("?")
        base, size = re.fullmatch(r"(\w+)(?:\((\d+)\))?\??", kind).groups()
        if value is None and optional:
            continue
        good = {"str": isinstance(value, str) and len(value) <= int(size or 0), "bool": isinstance(value, bool),
                "obj": isinstance(value, dict), "int": type(value) is int,
                "num": type(value) in (int, float) and abs(value) < 1e15}[base]
        if good and base == "str" and not value.isascii():
            try:
                value.encode()                  # half a surrogate pair: JSON can say it, nothing else can hold it
            except UnicodeEncodeError:
                good = False
        if not good:
            raise VpcError("bad_args", f"{name}: missing, or not of the right kind.")
        out[name] = value
    return out


def hello(core) -> dict:
    listed = json.dumps(registry.load(), sort_keys=True).encode()
    return {"pc": core.config.pc, "root_pub": b64u(core.key.public), "pin_set": core.pins.is_set,
            "off": core.store.state["off"], "switches": {**core.config.switches, "web_control": core.login.first},
            "registry_sha": hashlib.sha256(listed).hexdigest()}


def nonce(core) -> dict:
    return {"nonce": core.sessions.nonce(), "login": core.login.is_set, "root_pub": b64u(core.key.public)}


def auth(core, **given) -> dict:
    answer = core.pairing.auth(passed=given.pop("pass", None), **given)
    core.spawn(core.changes.look())             # a restart that is planned, for this new session
    return answer


def check(core, sid: str) -> dict:
    session = core.sessions.get(sid)
    entry = core.devices.get(session.device)
    until = core.sessions.until_wall(session.device)
    return {"unlocked": until is not None, "unlocked_until": until, "door": session.door, "device": session.device,
            "look_until": core.login.look_until(entry), "control": core.devices.controls(entry),
            "first": core.login.first_for(entry), "temp": entry["temp"], "login": bool(entry.get("login"))}


def caa(core, caa: bool) -> bool:
    core.caa = caa
    core.peers.write()              # page.json says it
    return True


def active(core, sid: str) -> bool:
    core.sessions.use(core.sessions.get(sid).device)
    return True


def end(core, sid: str) -> bool:
    core.sessions.end(sid)
    return True


def log(core, ev: str, detail: dict, sid: str | None = None) -> bool:
    if ev not in AGENT_EVENTS:
        raise VpcError("bad_args", "ev: the agent does not write that one.")
    if ev == "use":
        entry = registry.load().get(detail.get("act")) if isinstance(detail.get("act"), str) else None
        if not entry or entry["by"] != "A" or set(detail) - {"act", "args", "code"}:
            raise VpcError("bad_args", "detail: {act, args, code?} of an action of the agent.")
    if not isinstance(detail.get("args", {}), dict):
        raise VpcError("bad_args", "detail.args: an object.")
    device = None
    if sid is not None:
        device = core.sessions.device_of(sid)
    core.audit.from_agent(ev, detail, device)
    stuck = detail.get("code") == "failed"
    if ev == "change_reverted" and isinstance(detail.get("what"), str) and (stuck or sid is None):
        core.notices.reverted(detail["what"], stuck)        # with a sid he undid it himself and knows
    return True


def forward(core, app: str, title: str, body: str, chat: bool = True) -> bool:
    if core.config.shared:
        raise VpcError("refused", "Notifications of a shared PC are not forwarded.")
    core.notices.forward(app, title, body, chat)
    return True


async def notice(core, kind: str, text: str, view: str, tag: str, silent: bool = False,
                 locked_by: str | None = None) -> bool:
    """Whether somebody got it: a phone says so within PUSH_MAX seconds; the chat is sent to until Telegram has it."""
    if kind not in ("job", "disk", "away", "bot") or (view and view not in registry.PAGES):
        raise VpcError("bad_args", "kind, view: not one of the list.")
    if locked_by is not None:
        core.notices.locked(locked_by)              # this one is also a message in the chat, with a button
        return True
    took = core.notices.watched(kind, text, view, tag, silent).get("took")
    return took is not None and await asyncio.shield(took)     # a caller that leaves must not cancel the delivery


async def read(core, what: str):
    if what not in core.areas.reads:
        raise VpcError("not_supported", f"{core.config.pc} cannot read that.")
    return await core.areas.reads[what](core.context())


_S = {"sid": "str(64)"}
_SEALED = {**_S, "seal": "obj"}
OPS = {  # op: (the function, its fields)
    "hello": (hello, {}),
    "nonce": (nonce, {}),
    "auth": (auth, {"nonce": "str(64)", "device": "str(16)", "sig": "str(128)", "platform": "str(20)",
                    "init_data": "str(8192)?", "pub": "str(128)?", "pass": "str(2048)?", **_WHO}),
    "login": (lambda core, **g: core.login.attempt(**g),
              {"nonce": "str(64)", "pub": "str(128)", "sig": "str(128)", "browser": "str(20)", "os": "str(20)",
               "own": "bool", "seal": "obj", "window": "str(16)?", **_WHO}),
    "login_pass": (lambda core, sid, host: core.passes.give(sid, host), {**_S, "host": "str(200)"}),
    "pass": (lambda core, **g: {"look_until": core.passes.renew(g["sid"], g["pass"])}, {**_S, "pass": "str(2048)"}),
    "caa": (caa, {"caa": "bool"}),
    "pair": (lambda core, **g: core.pairing.pair(**g),
             {"nonce": "str(64)", "pub": "str(128)", "label": "str(200)", "platform": "str(20)", "mac": "str(64)",
              "init_data": "str(8192)?", "own": "bool?", **_WHO}),
    "web_begin":(lambda core, **g: core.web.begin(**g),
                  {"nonce": "str(64)", "pub": "str(128)", "commit": "str(64)", "window": "str(16)?", **_WHO}),
    "web_reveal": (lambda core, **g: core.web.reveal(**g),
                   {"nonce": "str(64)", "req": "str(32)", "n_b": "str(64)", "browser": "str(20)", "os": "str(20)",
                    "own": "bool", **_WHO}),
    "web_resume": (lambda core, **g: core.web.resume(**g),
                   {"nonce": "str(64)", "req": "str(32)", "sig": "str(128)", **_WHO}),
    "unlock": (lambda core, **g: core.unlocking.unlock(**g), _SEALED),
    "check": (check, _S), "active": (active, _S), "end": (end, _S),
    "act": (lambda core, **g: core.signed.act(**g),
            {**_S, "body": "str(4194304)", "sig": "str(128)", "opened_at": "num"}),
    "passkey_options": (lambda core, sid: core.unlocking.passkey_options(sid), _S),
    "bio_enroll": (lambda core, **g: core.unlocking.bio_enroll(**g), _SEALED),
    "log": (log, {"sid": "str(64)?", "ev": "str(20)", "detail": "obj"}),
    "forward": (forward, {"app": "str(200)", "title": "str(1000)", "body": "str(10000)", "chat": "bool?"}),
    "notice": (notice, {"kind": "str(20)", "text": "str(300)", "view": "str(40)", "tag": "str(60)", "silent": "bool?",
                        "locked_by": "str(200)?"}),
    "read": (read, {"what": "str(20)"}),
}


OPS.update({**peers.OPS, **invite.OPS, **bottoken.OPS})
_SETUPS = ("join", "leave", "reload", "setup")           # no command of their own: the setup sends them


def find(request: dict, root: bool) -> tuple:
    """(function, its checked arguments) of a request. root: it comes from uid 0."""
    op = request.get("op")
    if op == "admin":
        cmd = request.get("cmd")
        if isinstance(cmd, str) and cmd in ROOT and not root:
            command = "setup" if cmd in _SETUPS else cmd.removesuffix("_set")
            raise VpcError("refused", f"Only `sudo vpc {command}` does that.")
        work, spec = {**ADMIN, **ROOT}.get(cmd, (None, None)) if isinstance(cmd, str) else (None, None)
    else:
        work, spec = OPS.get(op, (None, None)) if isinstance(op, str) else (None, None)
    if not work:
        raise VpcError("unknown_action", "vpc-root does not know that.")
    return work, fields(request, spec)
