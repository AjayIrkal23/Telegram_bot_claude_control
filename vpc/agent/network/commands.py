"""Programs that read the network: in the C language, with /usr/sbin on the path, and a failure in plain words."""
import os

from ..context import VpcError


def environment(extra: dict | None = None) -> dict:
    """A service of the user has no /usr/sbin on its path on every Ubuntu; `iw`, `rfkill` and `ip` may stand there."""
    env = dict(os.environ) | (extra or {})
    env["LC_ALL"] = "C.UTF-8"
    env["PATH"] = f"{env.get('PATH', '/usr/bin:/bin')}:/usr/sbin:/sbin"
    return env


async def out(ctx, argv: list[str], timeout: float = 15, env: dict | None = None, ok: tuple = (0,)) -> str:
    """The output of a program that has to work."""
    rc, text, err = await ctx.run(argv, timeout=timeout, env=env or environment())
    if rc not in ok:
        said = next((line for line in (err or text).splitlines() if line.strip()), "")
        raise VpcError("failed", said.strip()[:200] or f"{argv[0]} did not work.")
    return text


async def maybe(ctx, argv: list[str], timeout: float = 10, env: dict | None = None) -> str:
    """The output of a program whose answer is one figure among many: empty when it is not there or does not work."""
    try:
        return await out(ctx, argv, timeout, env)
    except VpcError:
        return ""


def blocks(text: str) -> list[list[tuple[str, str]]]:
    """`nmcli -t` of several connections or devices: `NAME:value` lines, an empty line between them. A value is never
    escaped there, so only the first colon divides."""
    found: list[list[tuple[str, str]]] = [[]]
    for line in text.splitlines():
        if not line.strip():
            if found[-1]:
                found.append([])
            continue
        name, _, value = line.partition(":")
        found[-1].append((name, value))
    return [block for block in found if block]
