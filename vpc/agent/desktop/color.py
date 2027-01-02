"""Colour profiles of the monitors and printers, through `colormgr` (part of colord). Devices and profiles go by their
object paths, which are looked up and never taken from the app."""
import re

from ..context import VpcError
from . import probe

_FIELD = re.compile(r"^([A-Za-z ]+?(?: \d+)?):\s+(.*)$")
_ENGLISH = {"LC_ALL": "C.UTF-8"}        # colormgr writes the names of its fields in the language of the session


def parse(text: str) -> list[dict]:
    """The blocks of `colormgr get-devices` as {field: value}; "Profile 1" holds the profile's id."""
    found = []
    for block in text.strip().split("\n\n"):
        one = {match[1]: match[2].strip() for line in block.splitlines() if (match := _FIELD.match(line))}
        if "Object Path" in one:
            found.append(one)
    return found


async def _profile(ctx, profile_id: str, env: dict) -> tuple[str, str] | None:
    out = await probe.output(ctx, ["colormgr", "find-profile", profile_id], env | _ENGLISH)
    found = parse(out or "")
    if not found:
        return None
    return found[0]["Object Path"], found[0].get("Title") or profile_id


async def devices(ctx, env: dict) -> list[dict]:
    """[{path, name, enabled, profiles: [(path, title)]}]; the first profile is the default one."""
    found = []
    for one in parse(await probe.output(ctx, ["colormgr", "get-devices"], env | _ENGLISH) or ""):
        ids = [value for name, value in sorted(one.items()) if re.fullmatch(r"Profile \d+", name)]
        profiles = [p for p in [await _profile(ctx, i, env) for i in ids[:10]] if p]
        name = " ".join(filter(None, (one.get("Vendor"), one.get("Model")))) or one.get("Device ID", "Device")
        found.append({"path": one["Object Path"], "name": name, "enabled": one.get("Enabled") == "Yes",
                      "profiles": profiles})
    return found


async def set_(ctx, args: dict) -> None:
    env = await ctx.env()
    device = next((one for one in await devices(ctx, env) if one["path"] == args["device"]), None)
    if device is None:
        raise VpcError("not_found", "That device is not there.")
    commands = []
    if args.get("profile") is not None:
        if args["profile"] not in [path for path, _ in device["profiles"]]:
            raise VpcError("not_found", "That profile is not one of this device.")
        commands.append(["colormgr", "device-make-profile-default", device["path"], args["profile"]])
    if args.get("enabled") is not None:
        # "True" alone switches it on: any other word, also "true", switches it off and ends with 0
        commands.append(["colormgr", "device-set-enabled", device["path"], "True" if args["enabled"] else "False"])
    if not commands:
        raise VpcError("bad_args", "Nothing to change.")
    for argv in commands:
        rc, _, err = await ctx.run(argv, env=env, timeout=20)
        if rc != 0:
            raise VpcError("failed", err.strip()[:200] or "The colour service refused it.")
