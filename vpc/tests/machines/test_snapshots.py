"""The disks with a state of the tree installed: a run with a newer tree takes none away that another run stands on."""
import asyncio
import os
import time
from types import SimpleNamespace

from vpc.tests.machines import machine, tree


def test_a_snapshot_that_a_run_stands_on_or_that_is_young_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(tree, "HOME", tmp_path)
    images = tmp_path / "images"
    images.mkdir()
    for name in ("app-new", "app-old", "app-used", "app-young", "app-old-bot"):
        (images / f"{name}.qcow2").write_bytes(b"")
    before = time.time() - 3 * 3600
    for name in ("app-old", "app-used", "app-old-bot"):
        os.utime(images / f"{name}.qcow2", (before, before))
    run = tmp_path / "run" / "123-abcdef"
    run.mkdir(parents=True)
    (run / "base").write_text(str(images / "app-used.qcow2"))
    tree.forget("22.04-x11", images / "app-new.qcow2")
    assert sorted(one.stem for one in images.iterdir()) == ["app-new", "app-old-bot", "app-used", "app-young"]


def test_a_machine_says_which_snapshot_it_stands_on(tmp_path, monkeypatch):
    async def nothing(*_):
        return None
    monkeypatch.setattr(machine, "HOME", tmp_path)
    monkeypatch.setattr(machine, "sweep", lambda: None)
    monkeypatch.setattr(machine.qemu, "overlay", nothing)
    monkeypatch.setattr(machine.Machine, "start", nothing)
    monkeypatch.setattr(machine.Machine, "_stop", nothing)
    base = tmp_path / "app-1.qcow2"
    base.write_bytes(b"")

    async def look():
        async with machine.Machine("22.04-x11", base=base, place=SimpleNamespace()) as m:
            return (m.dir / "base").read_text()
    assert asyncio.run(look()) == str(base)
