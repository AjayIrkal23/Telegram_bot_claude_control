"""The ops of vpc-root's socket (contracts 8). What the agent sends is a stranger's text: every field is looked at for
its kind and length here, and for its meaning where it is used."""
import hashlib
import json
import re

from vpc.common import registry
from vpc.common.protocol import VpcError, b64u

AGENT_EVENTS = {"use", "change_kept", "change_reverted", "screen_open", "screen_close", "listen", "camera"}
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
            "off": core.store.state["off"], "switches": core.config.switches,
            "registry_sha": hashlib.sha256(listed).hexdigest()}


def auth(core, **given) -> dict:
    answer = core.pairing.auth(**given)
    core.spawn(core.changes.look())             # a restart that is planned, for this new session
    return answer


def check(core, sid: str) -> dict:
    session = core.sessions.get(sid)
    until = core.sessions.until_wall(session.device)
    return {"unlocked": until is not None, "unlocked_until": until, "door": session.door, "device": session.device}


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
    core.audit.write(ev, detail, device)
    stuck = detail.get("code") == "failed"
    if ev == "change_reverted" and isinstance(detail.get("what"), str) and (stuck or sid is None):
        core.notices.reverted(detail["what"], stuck)        # with a sid he undid it himself and knows
    return True


def forward(core, app: str, title: str, body: str, chat: bool = True) -> bool:
    if core.config.shared:
        raise VpcError("refused", "Notifications of a shared PC are not forwarded.")
    core.notices.forward(app, title, body, chat)
    return True


def notice(core, kind: str, text: str, view: str, tag: str, silent: bool = False) -> bool:
    if kind not in ("job", "disk", "away") or (view and view not in registry.PAGES):
        raise VpcError("bad_args", "kind, view: not one of the list.")
    core.notices.watched(kind, text, view, tag, silent)
    return True


async def read(core, what: str):
    if what not in core.areas.reads:
        raise VpcError("not_supported", f"{core.config.pc} cannot read that.")
    return await core.areas.reads[what](core.context())


_S = {"sid": "str(64)"}
_SEALED = {**_S, "seal": "obj"}
OPS = {  # op: (the function, its fields)
    "hello": (hello, {}),
    "nonce": (lambda core: {"nonce": core.sessions.nonce()}, {}),
    "auth": (auth, {"nonce": "str(64)", "device": "str(16)", "sig": "str(128)", "platform": "str(20)",
                    "init_data": "str(8192)?", **_WHO}),
    "pair": (lambda core, **g: core.pairing.pair(**g),
             {"nonce": "str(64)", "pub": "str(128)", "label": "str(200)", "platform": "str(20)", "mac": "str(64)",
              "init_data": "str(8192)?", **_WHO}),
    "web_begin": (lambda core, **g: core.web.begin(**g),
                  {"nonce": "str(64)", "pub": "str(128)", "commit": "str(64)", **_WHO}),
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
    "passkey_register": (lambda core, **g: core.unlocking.passkey_register(**g),
                         {**_S, "cred_id": "str(1400)", "spki": "str(2800)", "alg": "int", "client_data": "str(8192)",
                          "auth_data": "str(8192)"}),
    "bio_enroll": (lambda core, **g: core.unlocking.bio_enroll(**g), _SEALED),
    "log": (log, {"sid": "str(64)?", "ev": "str(20)", "detail": "obj"}),
    "forward": (forward, {"app": "str(200)", "title": "str(1000)", "body": "str(10000)", "chat": "bool?"}),
    "notice": (notice, {"kind": "str(20)", "text": "str(300)", "view": "str(40)", "tag": "str(60)", "silent": "bool?"}),
    "read": (read, {"what": "str(20)"}),
}


# admin: from the agent only what looks or takes away; the rest from uid 0

def _status(core) -> dict:
    return {"on": not core.store.state["off"], "pin_set": core.pins.is_set, "devices": len(core.devices.all),
            "browser_door": core.store.state["door"]}


def _devices(core) -> dict:
    return {"rows": core.devices.rows(), "browser_door": core.store.state["door"]}


def _done(work):
    def run(core, **given) -> bool:
        work(core, **given)
        return True
    return run


def _logged(event: str, work):
    """Without an app there is no `act` line, so the event itself says it."""
    def run(core) -> bool:
        core.audit.write(event)
        work(core)
        return True
    return run


def _close_door(core) -> None:
    core.audit.write("act", {"act": "vpc.web.door", "args": {"open": False}})
    core.web.close()


def _pair(core) -> dict:
    core.trust_clock()
    return core.pairing.new_code()


async def _pin(core, new_pin: str) -> bool:
    core.trust_clock()
    await core.pins.set(new_pin)
    core.lock_all()
    core.audit.write("lock_all", {"why": "sudo vpc pin"})
    return True


def _on(core) -> None:
    core.trust_clock()
    core.on()


def _log(core, verify: bool = False) -> dict:
    return core.audit.verify() if verify else core.audit.rows(None, 200)


ADMIN = {
    "status": (_status, {}), "devices": (_devices, {}),
    "remove": (_done(lambda core, device: core.devices.remove(device, "removed at the PC or in the chat")),
               {"device": "str(16)"}),
    "remove_browsers": (_done(lambda core: core.devices.remove_browsers()), {}),
    "lock_all": (_logged("lock_all", lambda core: core.lock_all()), {}),
    "off": (_logged("off", lambda core: core.off()), {}),
    "deny_web": (_done(lambda core, req: core.web.deny(req)), {"req": "str(32)"}),
    "close_door": (_done(_close_door), {}),
}
ROOT = {"pair": (_pair, {}), "pin": (_pin, {"new_pin": "str(200)"}), "on": (_done(_on), {}),
        "log": (_log, {"verify": "bool?"})}


def find(request: dict, root: bool) -> tuple:
    """(function, its checked arguments) of a request. root: it comes from uid 0."""
    op = request.get("op")
    if op == "admin":
        cmd = request.get("cmd")
        if isinstance(cmd, str) and cmd in ROOT and not root:
            raise VpcError("refused", f"Only `sudo vpc {cmd}` does that.")
        work, spec = {**ADMIN, **ROOT}.get(cmd, (None, None)) if isinstance(cmd, str) else (None, None)
    else:
        work, spec = OPS.get(op, (None, None)) if isinstance(op, str) else (None, None)
    if not work:
        raise VpcError("unknown_action", "vpc-root does not know that.")
    return work, fields(request, spec)
