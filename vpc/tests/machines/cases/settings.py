"""Every row of the settings (contracts 10.5): set through the app, read by the system with another tool, put back. A
row that this PC lacks has to say so, and the system has to agree. Of the rows made while the code runs, the shortcuts
stand in cases/__init__.py; the others and the language in data/desktop/settings_odd.py."""
import asyncio
import datetime

from vpc.agent.areas.settings_rows import ROWS
from vpc.tests.data.desktop.seat import seat
from vpc.tests.data.desktop.settings_odd import MADE, language_case, send, two_programs, view
from vpc.tests.data.desktop.settings_values import AGREES, BUTTONS, HOUSEKEEPING, INFO, lacks, other, says
from vpc.tests.machines.case import Case, keep, until
from vpc.tests.machines.cases.overview import SERVER, act, change_state
from vpc.tests.machines.device import Refused


async def _shows(world, row, value) -> None:
    async def there():
        return (await view(world, row.panel, row.id))["value"] == value
    await until(f"{row.id} = {value!r} in the app", there, 30, 1)


def _value_case(row) -> Case:
    async def do(world):
        if row.id.startswith("default."):
            await seat(world, two_programs(row.id.split(".")[1]))
        found = await view(world, row.panel, row.id)
        if found is None or found.get("absent"):
            return {"absent": found and found["absent"], "system": await seat(world, lacks(row) + "; true")}
        before = await seat(world, says(row))
        value = other(found)
        try:
            answer = await send(world, found, value)
        except Refused as no:
            if row.id != "rdp" or "no password yet" not in str(no):    # GNOME would switch it on and let nobody in
                raise
            return {"refused": str(no), "before": before, "after": await seat(world, says(row))}
        change = (answer or {}).get("change") if isinstance(answer, dict) else None
        if change:
            await change_state(world, change["id"], ("pending",))
        world.cache[row.id] = (found, before, change)

        async def moved():
            now = await seat(world, says(row))
            return now if now != before else None
        after = await until(f"the system after {row.id} = {value!r}", moved, 30, 1)
        await _shows(world, row, value)
        return {"sent": value, "before": before, "after": after}

    async def proof(world, found):
        keep(world, "proof.json", found)
        if "refused" in found:
            assert found["before"] == found["after"], found
        if "absent" in found:
            said = found["system"].split("\n")[:-1]
            assert said and set(said) == {"lacks"}, f"{row.id} is called absent, the system says {found['system']!r}"

    async def undo(world):
        if row.id not in world.cache:
            return
        was, before, change = world.cache.pop(row.id)
        if change:
            await act(world, "change.undo", {"id": change["id"]})
            await change_state(world, change["id"], ("reverted",))
        else:
            offered = [one["v"] for one in (await view(world, row.panel, row.id)).get("options") or []]
            if row.kind == "choice" and was["value"] not in offered:    # "Like the language" stands only while it holds
                await act(world, "settings.reset", {"id": row.id})
            else:
                await send(world, was, was["value"])

        async def back():
            return await seat(world, says(row)) == before
        await until(f"the system as before after {row.id}", back, 30, 1)
    return Case(do, proof, undo, dict(SERVER))


def _info_case(row) -> Case:
    async def do(world):
        found = await view(world, row.panel, row.id)
        if found is None or found.get("absent"):
            return found, await seat(world, lacks(row) + "; true")
        return found, await seat(world, INFO[row.id])

    async def proof(world, both):
        found, said = both
        keep(world, "proof.json", {"the app": found, "the system": said[:2000]})
        if found is None or found.get("absent"):
            assert said.split() == ["lacks"], f"{row.id} is called absent, the system says {said!r}"
            return
        value = found["value"]
        agrees = AGREES.get(row.id, lambda v, s: " ".join(v.split()) in " ".join(s.split()))
        assert agrees(value, said), f"{row.id}: the app says {value!r}, the system {said[:200]!r}"
    return Case(do, proof, None, dict(SERVER))


# ---- the buttons: what they clear is made first

def _button_case(row) -> Case:
    make, count = BUTTONS[row.id]

    async def do(world):
        found = await view(world, row.panel, row.id)
        await seat(world, make)
        before = (await seat(world, count)).strip()
        if found.get("absent"):              # asked directly, GNOME leaves it alone: no button could do it
            await seat(world, HOUSEKEEPING + "RemoveTempFiles")
            await asyncio.sleep(5)
            return found["absent"], before, (await seat(world, count)).strip()
        await act(world, "settings.set", {"id": row.id, "value": "true"})

        async def gone():
            return (await seat(world, count)).strip() == "0"
        await until(f"{row.id} has cleared it", gone, 30, 1)
        return None, before, "0"

    async def proof(world, found):
        absent, before, after = found
        keep(world, "proof.json", {"the app says": absent, "before": before, "after": after})
        assert before == "1" and after == ("1" if absent else "0"), found

    async def undo(world):
        await seat(world, "gsettings reset org.gnome.desktop.privacy old-files-age; rm -f /tmp/vpc-old-temp; true")
    return Case(do, proof, undo, dict(SERVER))


def _time_case() -> Case:
    """The clock goes two minutes forward; the machine starts from its snapshot afterwards."""
    row = next(one for one in ROWS if one.id == "time")

    async def do(world):
        await act(world, "sys.ntp", {"on": False})      # first: while the clock sets itself, the row has no value
        found = await view(world, row.panel, row.id)
        later = datetime.datetime.fromisoformat(found["value"]) + datetime.timedelta(minutes=2)
        sent = later.strftime("%Y-%m-%dT%H:%M")
        await send(world, found, sent)
        return sent, await seat(world, says(row))

    async def proof(world, found):
        keep(world, "proof.json", found)
        sent, said = found
        assert said.strip() == sent, found
    return Case(do, proof, None, dict(SERVER), breaks=True)


def _case(row) -> Case:
    if row.id == "time":
        return _time_case()
    if row.id == "language":
        return language_case(row)
    if row.kind == "info":
        return _info_case(row)
    return _button_case(row) if row.kind == "action" else _value_case(row)


# ---- the four actions themselves

async def _list(world):
    return await act(world, "settings.list", {"panel": "about"})


async def _list_proof(world, found) -> None:
    keep(world, "proof.json", found)
    assert [one["id"] for one in found] == [row.id for row in ROWS if row.panel == "about"], found


async def _index(world):
    return await act(world, "settings.index")


async def _index_proof(world, found) -> None:
    keep(world, "proof.json", {"rows": len(found)})
    ids = {one["id"] for one in found}
    assert {row.id for row in ROWS} <= ids and any(one.startswith("shortcuts.") for one in ids), len(found)


_DATE = "gsettings get org.gnome.desktop.interface clock-show-date"


async def _set(world):
    await act(world, "settings.set", {"id": "date", "value": "false"})


async def _set_proof(world, _) -> None:
    said = await seat(world, _DATE)
    keep(world, "proof.txt", said)
    assert said.strip() == "false", said


async def _reset(world):
    await seat(world, _DATE.replace(" get ", " set ") + " false")
    await act(world, "settings.reset", {"id": "date"})


async def _reset_proof(world, _) -> None:
    said = await seat(world, _DATE)
    keep(world, "proof.txt", said)
    assert said.strip() == "true", said


async def _date_back(world) -> None:
    await seat(world, _DATE.replace(" get ", " reset "))


CASES = {
    "settings.list": Case(_list, _list_proof, None, dict(SERVER)),
    "settings.index": Case(_index, _index_proof, None, dict(SERVER)),
    "settings.set": Case(_set, _set_proof, _date_back, dict(SERVER)),
    "settings.reset": Case(_reset, _reset_proof, _date_back, dict(SERVER)),
} | {f"setting.{row.id}": _case(row) for row in ROWS} | MADE
