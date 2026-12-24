"""Small looks at this PC that are no GSettings keys. Each answers None where it cannot be read, never a guess."""
import json
import shutil

from ..context import VpcError


async def output(ctx, argv: list[str], env: dict | None = None, timeout: float = 10) -> str | None:
    try:
        rc, out, _ = await ctx.run(argv, env=env, timeout=timeout)
    except VpcError:
        return None
    return out if rc == 0 else None


async def bus(ctx, name: str, path: str, iface: str, prop: str, env: dict | None = None):
    """A property on the session bus (with `env`) or on the system bus."""
    where = ["busctl", "--user"] if env else ["busctl", "--system"]
    out = await output(ctx, [*where, "--json=short", "get-property", name, path, iface, prop], env)
    try:
        return json.loads(out)["data"] if out else None
    except (ValueError, KeyError):
        return None


async def reply(ctx, argv: list[str], env: dict | None = None):
    """The `data` of a `busctl --json=short call …`."""
    out = await output(ctx, argv, env)
    try:
        return json.loads(out)["data"] if out else None
    except (ValueError, KeyError):
        return None


def installed(program: str) -> bool:
    return shutil.which(program, path="/usr/bin:/usr/sbin:/bin:/snap/bin") is not None


async def unit_enabled(ctx, unit: str, user: bool = False) -> str | None:
    """`enabled`, `disabled`, `masked` …; None when there is no such unit."""
    try:
        rc, out, _ = await ctx.run(["systemctl", *(["--user"] if user else []), "is-enabled", unit], timeout=10,
                                   env=await ctx.env() if user else None)
    except VpcError:
        return None
    return out.strip() or None
