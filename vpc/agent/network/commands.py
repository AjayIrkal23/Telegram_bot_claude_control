"""Programs that read the network: in the C language, with /usr/sbin on the path, and a failure in plain words.

Here the agent decides once what a PC without NetworkManager answers (contracts 29): an nmcli that fails on it is
`not_supported`, with the sentence of the contract, not an error of the program."""
import os

from ...root.verbs.nmcli import NO_NM, RUNNING
from ..context import VpcError


async def managed(ctx) -> bool:
    """NetworkManager is active and answers (`caps.nm`). An Ubuntu Server has no nmcli at all."""
    try:
        rc, text, _ = await ctx.run(RUNNING, timeout=8, env=environment())
    except VpcError:
        return False
    return rc == 0 and text.strip() != "not running"


async def _need(ctx, argv: list[str]) -> None:
    if argv[0] == "nmcli" and not await managed(ctx):
        raise VpcError("not_supported", NO_NM.format(pc=ctx.pc))


def environment(extra: dict | None = None) -> dict:
    """A service of the user has no /usr/sbin on its path on every Ubuntu; `iw`, `rfkill` and `ip` may stand there.
    glibc before 2.39 translates by LANGUAGE also where LC_ALL is C.UTF-8, and `connected` would be `verbunden`."""
    env = dict(os.environ) | (extra or {})
    env["LC_ALL"] = "C.UTF-8"
    env.pop("LANGUAGE", None)
    env["PATH"] = f"{env.get('PATH', '/usr/bin:/bin')}:/usr/sbin:/sbin"
    return env


async def out(ctx, argv: list[str], timeout: float = 15, env: dict | None = None, ok: tuple = (0,)) -> str:
    """The output of a program that has to work."""
    try:
        rc, text, err = await ctx.run(argv, timeout=timeout, env=env or environment())
    except VpcError:
        await _need(ctx, argv)
        raise
    if rc not in ok:
        await _need(ctx, argv)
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
    escaped there, so only the first colon divides, and a name may hold what `splitlines` takes for a line's end."""
    found: list[list[tuple[str, str]]] = [[]]
    for line in text.split("\n"):
        if not line.strip():
            if found[-1]:
                found.append([])
            continue
        name, _, value = line.partition(":")
        found[-1].append((name, value))
    return [block for block in found if block]
