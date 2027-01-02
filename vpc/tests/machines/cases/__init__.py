"""The cases, by row id: `cases/<area>.py` exports `CASES`. Here stand the two general ones (test-machines.md 3): every
page of the registry at both sizes, and one of the shortcuts, whose ids differ from PC to PC, set, read and put back
(the other such families: data/desktop/settings_odd.py). A case of an area file for the same row takes their place."""
import asyncio
import importlib
import json
import pkgutil
from pathlib import Path

from vpc.common import registry
from vpc.tests.machines.case import Case
from vpc.tests.machines.machine import USER

PAGES_JS = Path(__file__).resolve().parents[1] / "fakes/pages.mjs"
WEB = Path(__file__).resolve().parents[3] / "web"
NO_DESKTOP = {"server": "the row belongs to the desktop, and a server has none"}


def page_case(page: str) -> Case:
    async def look(world, size: str) -> dict:
        from vpc.tests.machines.bench import pair_code
        job = {"web": str(WEB), "host": world.s.who["host"], "port": world.s.front.port, "pc": world.s.who["pc"],
               "page": page, "size": size, "pin": world.s.who["pin"],
               "code": await pair_code(world.m),                                # a new code ends the one before
               "profile": str(world.s.out / "chrome"), "out": str(world.out)}
        node = await asyncio.create_subprocess_exec("node", str(PAGES_JS), json.dumps(job), cwd=WEB,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            out, error = await asyncio.wait_for(node.communicate(), 120)
        finally:
            if node.returncode is None:
                node.kill()
                await node.wait()
        if node.returncode:
            raise RuntimeError(f"the browser: {error.decode(errors='replace')[-1500:]}")
        return json.loads(out.decode().strip().split("\n")[-1])

    async def do(world):
        return [await look(world, size) for size in ("phone", "computer")]

    async def proof(world, found):
        (world.out / "page.json").write_text(json.dumps(found, indent=1))
        for look in found:
            assert not look["locked"], f"{look['size']}: the page did not unlock"
            assert not look["console"], f"{look['size']}: the console says {look['console'][0][:200]}"
            assert not look["misfits"], f"{look['size']}: the fit check finds {look['misfits'][0]}"
            assert look["text"], f"{look['size']}: the page is empty"
    return Case(do, proof)


def other(row: dict) -> object:
    """A value of this row's kind that is not the one it has."""
    value, kind = row.get("value"), row["kind"]
    if kind == "toggle":
        return not value
    if kind == "choice":
        return next(option["v"] for option in row["options"] if option["v"] != value)
    if kind == "list":
        return [] if value == ["<Super><Shift>F12"] else ["<Super><Shift>F12"]
    if kind in ("slider", "number"):
        return row.get("min", 0) if value != row.get("min", 0) else row.get("max", 1)
    return "vpc-test" if value != "vpc-test" else "vpc-test-2"


def family_case(panel: str, prefix: str, system) -> Case:
    """`system(row)`: the command that asks the system itself, run as the user."""
    async def rows(world) -> dict:
        return {row["id"]: row for row in await world.d.act("settings.list", {"panel": panel})}

    async def do(world):
        found = [row for row_id, row in (await rows(world)).items()
                 if row_id.startswith(prefix) and not row.get("absent")
                 and row["kind"] not in ("info", "action") and not row.get("rev")]
        if not found:
            raise AssertionError(f"the panel {panel} has no row {prefix}… that can be set")
        row, value = found[0], other(found[0])
        _, before, _ = await world.m.run(system(row), user=USER)
        world.cache[prefix] = (row, before)
        await world.d.act("settings.set", {"id": row["id"], "value": json.dumps(value)})
        return row, value, before

    async def proof(world, got):
        row, value, before = got
        now = (await rows(world))[row["id"]]["value"]
        _, system_now, _ = await world.m.run(system(row), user=USER)
        (world.out / "setting.json").write_text(json.dumps(
            {"id": row["id"], "sent": value, "app": now, "system before": before, "system after": system_now}))
        assert now == value, f"{row['id']} reads {now!r} after it was set to {value!r}"
        assert system_now != before, f"the system still says {system_now.strip()!r} for {row['id']}"

    async def undo(world):
        row, before = world.cache.pop(prefix)
        await world.d.act("settings.set", {"id": row["id"], "value": json.dumps(row["value"])})
        _, now, _ = await world.m.run(system(row), user=USER)
        assert now == before, f"{row['id']}: the system says {now.strip()!r}, before {before.strip()!r}"
    return Case(do, proof, undo, dict(NO_DESKTOP))


def _shortcut(row: dict) -> str:
    from vpc.agent.desktop.dynamic import SHORTCUTS
    _, short, key = row["id"].split(".", 2)
    return f"gsettings get {SHORTCUTS[short]} {key}"


def general() -> dict[str, Case]:
    made = {f"page.{page}": page_case(page) for page in registry.PAGES}
    made["setting.shortcuts.*"] = family_case("keyboard", "shortcuts.", _shortcut)
    return made


def load() -> dict[str, Case]:
    cases, seen = general(), {}
    for part in pkgutil.iter_modules(__path__):
        module = importlib.import_module(f"{__name__}.{part.name}")
        for row_id, case in module.CASES.items():
            if row_id in seen:
                raise ValueError(f"two cases for {row_id}: {seen[row_id]} and {part.name}")
            seen[row_id], cases[row_id] = part.name, case
    return cases
