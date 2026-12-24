"""The same rows on a shared PC with GNOME 42 and X11: what depends on the version is decided by the keys that exist
there, what must not be undone from afar by `shared`, never by a name."""
import asyncio
import json

import pytest
from data.desktop import girni
from data.desktop.machine import Machine

from vpc.agent.areas import settings
from vpc.agent.context import VpcError

PANELS = ["displays", "power", "multitasking", "appearance", "dock", "accessibility", "privacy", "notifications",
          "region", "sharing"]


@pytest.fixture
def rows(tmp_path, monkeypatch):
    machine = Machine(tmp_path, session="x11", shared=True, pc="girni")
    machine.lacks = girni.LACKS
    machine.install(monkeypatch)

    async def all_of_them():
        found = {}
        for panel in PANELS:
            found |= {row["id"]: row for row in await settings.listing(machine.ctx, {"panel": panel})}
        return found
    return machine, asyncio.run(all_of_them())


@pytest.mark.parametrize("row_id", [
    "xwayland.scale", "restore", "a.shapes", "tiling.popup", "tiling.groups", "screentime.history",
    "screentime.limit", "screentime.seconds", "screentime.grayscale", "breaks.selected", "breaks.interval",
    "breaks.duration", "breaks.sound", "weekstart"])
def test_a_key_that_this_gnome_does_not_have_is_grey(rows, row_id):
    _, found = rows
    assert found[row_id]["absent"] == "girni does not have this setting." and found[row_id]["value"] is None


def test_the_accent_of_an_older_gnome_goes_through_the_theme(rows):
    _, found = rows
    assert "accent" not in found and found["accent.g"]["value"] is not None
    assert not found["accent.g"].get("absent") and found["frac"]["value"] is False


@pytest.mark.parametrize("row_id,reason", [
    ("suspend.ac", "girni must stay on."), ("ssh", "Only somebody at girni could undo this."),
    ("ntp", "A server keeps its time zone."), ("time", "A server keeps its time zone."),
    ("timezone", "A server keeps its time zone."), ("autotz", "A server keeps its time zone."),
    ("forward", "Colleagues use girni, whose messages would go with yours.")])
def test_a_shared_pc_says_why_not(rows, row_id, reason):
    _, found = rows
    assert found[row_id]["absent"] == reason


def test_an_absent_row_is_not_written(rows):
    machine, _ = rows
    for row_id in ("restore", "suspend.ac"):
        with pytest.raises(VpcError) as error:
            asyncio.run(settings.set_(machine.ctx, {"id": row_id, "value": json.dumps(False)}))
        assert error.value.code == "not_supported", row_id
