"""Secrets out of command lines and action arguments, for the agent and vpc-root alike (security.md 4.7,
contracts 16): passwords, tokens, keys, logins in addresses, `text` and `secret` never come out; the rest stays
readable, and when in doubt it hides. Anybody may have written what is read here, so it runs in linear time."""
import json
import os
import re

from .mask_rules import secret_name
from .mask_words import HIDE, NAME, Reader
from .protocol import unb64u

_BOT_TOKEN = re.compile(r"(?<![0-9])[0-9]{6,12}:[A-Za-z0-9_-]{30,}")
_LINE = re.compile(r"vpc1\.[A-Za-z0-9_-]{8,}")       # the line of the server and an invitation (contracts 27.2, 27.3)
# the join secret is 64 hex like any checksum, so only its name gives it away: `"join": "…"`, `?join=…`, `--join …`.
# shortcut: one that stands alone is not told from a SHA-256, which the log has to show
_JOIN = re.compile(r"(join[\\\"'=:\s]{1,16})[0-9a-f]{64}(?![0-9a-f])", re.I)
_PREFIXES = ("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_", "glpat-", "sk-", "xoxa-", "xoxb-", "xoxp-",
             "xoxr-", "xoxs-", "xoxe.", "xapp-", "AIza", "GOCSPX-", "hf_", "npm_", "pypi-AgE", "sk_live_", "sk_test_",
             "rk_live_", "whsec_", "ya29.", "glsa_", "shpat_", "dop_v1_", "tskey-", "SG.", "gsk_")
_DEEPEST = 8                    # so deep lists and objects are followed; what lies below is hidden
_ONCE = {("vpc.web.approve", "number"), ("bt.answer", "value")}                  # one-time secrets, plainly named
# named like a secret and none: a signal, a setting's name, which session, and another PC's public key, which the
# audit log has to show
_PLAIN = {("proc.signal", "sig"), ("proc.signal_any", "sig"), ("proc.protected", "sig"), ("vpc.prefs.set", "key"),
          ("claude.stop", "key"), ("claude.clear", "key"), ("vpc.login.trust", "key")}


def _looks_like_one(run: str) -> bool:
    """A token or key by its own shape, whatever stands around it."""
    if len(run) < 20:
        return False
    if run.startswith(_PREFIXES) or (run.startswith(("AKIA", "ASIA")) and len(run) == 20):
        return True
    if len(run) >= 30 and run.startswith("eyJ"):            # a JSON Web Token, or other JSON in base64
        return True
    # long and mixed, without separators: hex ids of containers and commits have no capitals and stay
    mixed = (str.isupper, str.islower, str.isdigit)
    return len(run) >= 32 and run.isalnum() and all(any(map(test, run)) for test in mixed)


def _key_at(text: str) -> int:
    """Where a private key in PEM form begins, -1 without one. A certificate may stand before it."""
    return next((found.start() for found in re.finditer("-----BEGIN", text)
                 if "KEY" in text[found.start():found.start() + 60]), -1)


def _each(value, depth: int):
    """What came out of JSON, with each text in it masked by itself."""
    if depth > _DEEPEST:
        return HIDE
    if isinstance(value, str):
        return command([value], depth)
    if isinstance(value, list):
        return [_each(item, depth + 1) for item in value]
    if isinstance(value, dict):
        return {command([name], depth): HIDE if secret_name(name) else _each(item, depth + 1)
                for name, item in value.items()}
    return value


def _json(text: str, depth: int) -> str | None:
    """None: it is no JSON. Read as one text, the quotes of a command in it and those of JSON would be mixed up."""
    if text.lstrip()[:1] not in ("{", "["):
        return None
    try:
        return json.dumps(_each(json.loads(text), depth + 1), ensure_ascii=False)
    except (ValueError, RecursionError):
        return None


def command(line, depth: int = 0) -> str:
    """line: an argv, or a command line as one text. Valid UTF-8, with *** for every secret. depth: only for _each."""
    reader = Reader()
    if isinstance(line, str):
        shown = _json(line, depth) or reader.text(line.replace("\0", " "))
    else:
        parts, previous = [], ""
        for element in line:
            parts.append((not reader.next and _json(element, depth)) or reader.element(element, previous))
            previous = element
        shown = " ".join(part for part in parts if part)
    if (begin := _key_at(shown)) >= 0:
        shown = shown[:begin] + HIDE
    shown = _LINE.sub(HIDE, _BOT_TOKEN.sub(HIDE, shown))
    shown = _JOIN.sub(lambda m: m[1] + HIDE, shown)
    shown = NAME.sub(lambda m: HIDE if _looks_like_one(m[0]) else m[0], shown)
    return shown.encode("utf-8", "replace").decode()


def holds_secret(text: str) -> bool:
    """A secret by its own shape in the text of a file: the editor keeps no draft of such a file (contracts 23.1)."""
    return (_key_at(text) >= 0 or any(shape.search(text) for shape in (_BOT_TOKEN, _LINE, _JOIN))
            or any(_looks_like_one(found[0]) for found in NAME.finditer(text)))


def _from_b(value):
    try:
        if isinstance(value, list):
            return [os.fsdecode(unb64u(item)) for item in value]
        return os.fsdecode(unb64u(value))
    except ValueError:
        return HIDE


def _value(action_id: str, value, depth: int):
    if depth > _DEEPEST:
        return HIDE
    if isinstance(value, str):
        return command([value])[:200]
    if isinstance(value, list):
        return [_value(action_id, item, depth + 1) for item in value[:5]]
    if isinstance(value, dict):
        return args(action_id, value, depth + 1)
    return value if value is None or isinstance(value, (bool, int, float)) else HIDE


def args(action_id: str, given, depth: int = 0) -> dict:
    """The arguments as the audit log keeps them: no `secret`, no `text`, masked like command lines, a text cut at
    200 characters and a list at 5 entries."""
    out: dict = {}
    for name, value in given.items() if isinstance(given, dict) else ():
        key = name.removesuffix("_b")               # a path sent as bytes is shown as the path it is
        if key in ("secret", "text"):
            continue
        if key != name:
            value = _from_b(value)
        hidden = (action_id, key) in _ONCE or key == "join" or (secret_name(key) and (action_id, key) not in _PLAIN)
        shown = HIDE if hidden else _value(action_id, value, depth)
        out[key] = (out[key] + shown)[:5] if isinstance(out.get(key), list) and isinstance(shown, list) else shown
    return out
