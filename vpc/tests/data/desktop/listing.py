"""What the tests of the settings' rows share: the fake PC and the three requests of a page. No tests in here."""
import asyncio
import json
import subprocess

import pytest
from data.desktop.machine import Machine

from vpc.agent.areas import settings


@pytest.fixture
def machine(tmp_path, monkeypatch):
    made = Machine(tmp_path)
    made.install(monkeypatch)
    pictures = tmp_path / "data" / "backgrounds"
    pictures.mkdir(parents=True)
    (pictures / "own_one.png").write_bytes(b"x")
    return made


def run(work):
    return asyncio.run(work)


async def listed(machine, panel):
    return await settings.listing(machine.ctx, {"panel": panel})


async def one(machine, panel, row_id):
    return next(r for r in await listed(machine, panel) if r["id"] == row_id)


def set_(machine, row_id, value):
    return settings.set_(machine.ctx, {"id": row_id, "value": json.dumps(value)})


def gnome_has(schema: str, key: str) -> bool:
    """Asked of this PC's GNOME itself, not of the code under test: 42 and 50 do not have the same keys."""
    said = subprocess.run(["gsettings", "list-keys", schema], capture_output=True, text=True, timeout=20)
    return key in said.stdout.split()
