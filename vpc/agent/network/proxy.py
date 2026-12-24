"""The proxy of the desktop, in gsettings (`net.proxy.set`, `net.proxy` of the topic `net`). It changes nothing that
could cut the link to the app: the app's own connection does not go through the desktop's proxy."""
import re
from urllib.parse import urlsplit

from ..context import VpcError
from . import commands

SCHEMA = "org.gnome.system.proxy"
KINDS = ("http", "https", "socks")
_HOST = re.compile(r"[A-Za-z0-9._-]{1,253}|\[[0-9a-fA-F:]{2,45}\]")


async def _env(ctx) -> dict:
    return commands.environment(await ctx.env())


def parse(text: str) -> dict:
    """`org.gnome.system.proxy.http host 'x'` lines -> {".http.host": "x"}."""
    found = {}
    for line in text.splitlines():
        words = line.split(" ", 2)
        if len(words) == 3:
            value = words[2].strip()
            if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            found[f"{words[0].removeprefix(SCHEMA)}.{words[1]}"] = value
    return found


async def read(ctx) -> dict | None:
    """None where this PC has no desktop settings."""
    text = await commands.maybe(ctx, ["gsettings", "list-recursively", SCHEMA], env=await _env(ctx))
    found = parse(text)
    if ".mode" not in found:
        return None
    hosts = {kind: f"{host}:{found.get(f'.{kind}.port', '0')}" if (host := found.get(f".{kind}.host")) else ""
             for kind in KINDS}
    return {"mode": found[".mode"], **hosts, "url": found.get(".autoconfig-url", "")}


def _address(kind: str, text: str) -> tuple[str, int]:
    """`host:port`, or nothing to take the proxy of this kind away."""
    if not text:
        return "", 0
    host, _, port = text.rpartition(":")
    if not _HOST.fullmatch(host) or not port.isdigit() or not 0 < int(port) < 65536:
        raise VpcError("bad_args", f"{kind.upper()} proxy: a name or address, a colon and the port.")
    return host.strip("[]"), int(port)


def _url(text: str) -> str:
    parts = urlsplit(text)
    unsafe = any(c in " '\"\\" or c < " " for c in text)
    if text and (parts.scheme not in ("http", "https") or not parts.netloc or unsafe):
        raise VpcError("bad_args", "The address of the settings file starts with http:// or https://.")
    return text


def plan(args: dict) -> list[list[str]]:
    """The gsettings calls for these arguments. Strings are quoted, so that a name can never be read as a value."""
    mode = args["mode"]
    calls = []
    if mode == "manual":
        for kind in KINDS:
            if kind in args:
                host, port = _address(kind, args[kind])
                where = f"{SCHEMA}.{kind}"
                calls += [["set", where, "host", f"'{host}'"], ["set", where, "port", str(port)]]
    elif mode == "auto" and "url" in args:
        calls.append(["set", SCHEMA, "autoconfig-url", f"'{_url(args['url'])}'"])
    return [["gsettings", *call] for call in calls] + [["gsettings", "set", SCHEMA, "mode", f"'{mode}'"]]


async def set_(ctx, args: dict) -> None:
    env = await _env(ctx)
    for argv in plan(args):                     # all are checked before the first is run
        await commands.out(ctx, argv, env=env)
