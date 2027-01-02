"""The rows of the monitors (contracts 10.3, 10.4): Virtual-2 gets another resolution, is left or kept, and xrandr and
monitors.xml say what holds. The layout that was there is put back and kept."""
import json

from vpc.tests.data.desktop.seat import seat
from vpc.tests.machines.case import Case, keep, until
from vpc.tests.machines.cases.overview import SERVER, act, change_state, topic

SECOND = "Virtual-2"
_PLACE = ("connector", "mode", "x", "y", "scale", "transform", "primary", "enabled", "mirror_of")


async def _monitors(world) -> list[dict]:
    return (await topic(world, "displays", {}))["monitors"]


def _layout(monitors: list[dict], **second) -> str:
    """What the page sends: every monitor, the second one with what is changed, and all side by side again (the page's
    `settle`): Mutter refuses the gap that a monitor which shrank would leave before a third one."""
    found = [{name: one[name] for name in _PLACE if name in one} | (second if one["connector"] == SECOND else {})
             for one in monitors]
    wide = {one["connector"]: {mode["id"]: mode["w"] for mode in one["modes"]} for one in monitors}
    at = 0
    for one in sorted(found, key=lambda one: one["x"]):
        one["x"] = at
        at += round(wide[one["connector"]][one["mode"]] / one["scale"])
    return json.dumps(found)


async def _size(world) -> str:
    said = await seat(world, "xrandr --listmonitors")
    line = next(line for line in said.splitlines() if line.endswith(SECOND))
    return line.split()[2].split("+")[0]                  # "800/212x600/159"


async def _sized(world, width: int) -> str:
    async def there():
        size = await _size(world)
        return size if size.startswith(f"{width}/") else None
    return await until(f"{SECOND} {width} wide", there, 20, 1)


async def _change(world, layout: str, end: str, state: str) -> str:
    change = (await act(world, "display.apply", {"layout": layout}))["change"]
    await change_state(world, change["id"], ("pending",))
    await act(world, end, {"id": change["id"]})
    await change_state(world, change["id"], (state,))
    return change["id"]


async def _apply(world):
    monitors = await _monitors(world)
    world.cache["layout"] = _layout(monitors)
    second = next(one for one in monitors if one["connector"] == SECOND)
    smaller = next(mode for mode in second["modes"] if mode["w"] == 800 and mode["h"] == 600)
    wanted = _layout(monitors, mode=smaller["id"], scale=1.0)
    change = (await act(world, "display.apply", {"layout": wanted}))["change"]
    await change_state(world, change["id"], ("pending",))
    seen = {"applied": await _sized(world, 800)}
    await act(world, "change.undo", {"id": change["id"]})
    await change_state(world, change["id"], ("reverted",))
    seen["left"] = await _sized(world, 1024)
    await _change(world, wanted, "change.keep", "kept")
    seen["kept"] = await _sized(world, 800)
    seen["saved for the next login"] = "800" in await seat(world, "cat ~/.config/monitors.xml")
    return seen


async def _apply_proof(world, seen) -> None:
    keep(world, "proof.json", seen)
    assert seen["saved for the next login"], seen


async def _apply_back(world) -> None:
    await _change(world, world.cache["layout"], "change.keep", "kept")
    await _sized(world, 1024)


async def _displays(world):
    return await _monitors(world)


async def _displays_proof(world, found) -> None:
    said = await seat(world, "xrandr --current")
    keep(world, "proof.json", {"the app": found, "xrandr": said})
    connected = {line.split()[0] for line in said.splitlines() if " connected" in line}
    assert {one["connector"] for one in found} == connected, (found, connected)
    for one in found:
        mode = next(mode for mode in one["modes"] if mode["id"] == one["mode"])
        assert f"{mode['w']}x{mode['h']}+{one['x']}+{one['y']}" in said, (one, said)


CASES = {
    "display.apply": Case(_apply, _apply_proof, _apply_back, dict(SERVER)),
    "topic.displays": Case(_displays, _displays_proof, None, dict(SERVER)),
}
