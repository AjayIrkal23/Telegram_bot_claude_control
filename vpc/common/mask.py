"""Secrets out of command lines and action arguments, for the agent and vpc-root alike (security.md 4.7,
contracts 16): passwords, tokens, keys, logins in addresses, `text` and `secret` never come out; the rest stays
readable, and when in doubt it hides. Anybody may have written what is read here, so it runs in linear time."""
import os
import re

from .mask_words import HIDE, NAME, Reader, secret_name
from .protocol import unb64u

_BOT_TOKEN = re.compile(r"(?<![0-9])[0-9]{6,12}:[A-Za-z0-9_-]{30,}")
_PREFIXES = ("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_", "glpat-", "sk-", "xoxa-", "xoxb-", "xoxp-",
             "xoxr-", "xoxs-", "AIza", "hf_", "npm_")
_ONCE = {("vpc.web.approve", "number"), ("bt.answer", "value")}                  # one-time secrets, plainly named
# named like a secret and none: a signal, a setting's name, which session, and another PC's public key, which the
# audit log has to show
_PLAIN = {("proc.signal", "sig"), ("proc.signal_any", "sig"), ("proc.protected", "sig"), ("vpc.prefs.set", "key"),
          ("claude.stop", "key"), ("claude.clear", "key"), ("vpc.login.trust", "key")}


def _looks_like_one(run: str) -> bool:
    """A token or key by its own shape, whatever stands around it."""
    if len(run) < 20:
        return False
    if run.startswith(_PREFIXES) or (run.startswith("AKIA") and len(run) == 20):
        return True
    if len(run) >= 30 and run.startswith("eyJ"):            # a JSON Web Token, or other JSON in base64
        return True
    # long and mixed, without separators: hex ids of containers and commits have no capitals and stay
    mixed = (str.isupper, str.islower, str.isdigit)
    return len(run) >= 32 and run.isalnum() and all(any(map(test, run)) for test in mixed)


def command(line) -> str:
    """line: an argv, or a command line as one text. Valid UTF-8, with *** for every secret."""
    reader = Reader()
    if isinstance(line, str):
        shown = reader.text(line.replace("\0", " "))
    else:
        parts, previous = [], ""
        for element in line:
            parts.append(reader.element(element, previous))
            previous = element
        shown = " ".join(part for part in parts if part)
    begin = shown.find("-----BEGIN")
    if begin >= 0 and "KEY" in shown[begin:begin + 60]:
        shown = shown[:begin] + HIDE
    shown = _BOT_TOKEN.sub(HIDE, shown)
    shown = NAME.sub(lambda m: HIDE if _looks_like_one(m[0]) else m[0], shown)
    return shown.encode("utf-8", "replace").decode()


def holds_secret(text: str) -> bool:
    """A secret by its own shape in the text of a file: the editor keeps no draft of such a file (contracts 23.1)."""
    return (any("KEY" in text[found.start():found.start() + 60] for found in re.finditer("-----BEGIN", text))
            or _BOT_TOKEN.search(text) is not None
            or any(_looks_like_one(found[0]) for found in NAME.finditer(text)))


def _from_b(value):
    try:
        if isinstance(value, list):
            return [os.fsdecode(unb64u(item)) for item in value]
        return os.fsdecode(unb64u(value))
    except ValueError:
        return HIDE


def _value(action_id: str, value):
    if isinstance(value, str):
        return command([value])[:200]
    if isinstance(value, list):
        return [_value(action_id, item) for item in value[:5]]
    if isinstance(value, dict):
        return args(action_id, value)
    return value if value is None or isinstance(value, (bool, int, float)) else HIDE


def args(action_id: str, given) -> dict:
    """The arguments as the audit log keeps them: no `secret`, no `text`, masked like command lines, a text cut at
    200 characters and a list at 5 entries."""
    out: dict = {}
    for name, value in given.items() if isinstance(given, dict) else ():
        key = name.removesuffix("_b")               # a path sent as bytes is shown as the path it is
        if key in ("secret", "text"):
            continue
        if key != name:
            value = _from_b(value)
        hidden = (action_id, key) in _ONCE or (secret_name(key) and (action_id, key) not in _PLAIN)
        shown = HIDE if hidden else _value(action_id, value)
        out[key] = (out[key] + shown)[:5] if isinstance(out.get(key), list) and isinstance(shown, list) else shown
    return out
