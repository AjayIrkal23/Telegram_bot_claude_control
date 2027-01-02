"""His own keyboard shortcuts (name, command, keys): a list of paths in the media keys, each with its three keys. The
command runs at the PC when the keys are pressed there; nothing here runs it."""
import re

from ..context import VpcError
from . import gs
from .read import Look, ok

SCHEMA = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"
FOLDER = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
FIELDS = ("name", "command", "binding")
BINDING = re.compile(r"(?=.)(<[A-Za-z0-9_]{1,20}>){0,5}[A-Za-z0-9_]{0,40}")
MOST = 40


def _ops(what: str, path: str, values: dict | None = None) -> list:
    return [gs.op(what, (SCHEMA, name, path), **({"value": values[name]} if values else {})) for name in FIELDS]


async def _entries(ctx, env: dict, paths: list) -> list[dict]:
    results = iter(await gs.batch(ctx, [op for path in paths for op in _ops("read", path)], env))
    return [{name: next(results).get("value", "") for name in FIELDS} for _ in paths]


async def read(look: Look, row, got: list) -> dict:
    return {"value": await _entries(look.ctx, look.env, ok(got)[0]["value"])}


def check(value, there: list) -> list[dict]:
    """What is `there` already was made at the PC and stays as it is, however long; else it would block every change."""
    if not isinstance(value, list) or len(value) > max(MOST, len(there)):
        raise VpcError("bad_args", f"A list of at most {MOST} shortcuts.")
    for one in value:
        if one in there:
            continue
        if not isinstance(one, dict) or set(one) != set(FIELDS) or not all(isinstance(v, str) for v in one.values()):
            raise VpcError("bad_args", "A shortcut has a name, a command and keys.")
        if not (0 < len(one["name"]) <= 80 and 0 < len(one["command"]) <= 500 and
                all(c.isprintable() for c in one["name"] + one["command"])):
            raise VpcError("bad_args", "A name and a command, each on one line.")
        if one["binding"] and not BINDING.fullmatch(one["binding"]):
            raise VpcError("bad_args", f"{one['binding'][:40]} is no key.")
    return value


async def writes(ctx, env: dict, keys: tuple, value: list, got: list) -> list:
    """The operations that make the list `value`: the entries under custom0, custom1 …, and the rest taken back."""
    before = ok(got)[0]["value"]
    paths = [f"{FOLDER}custom{n}/" for n in range(len(value))]
    ops = [op for path, one in zip(paths, value) for op in _ops("write", path, one)]
    ops.append(gs.op("write", keys[0], value=paths))
    ops += [op for path in before if path not in paths for op in _ops("reset", path)]
    return ops
