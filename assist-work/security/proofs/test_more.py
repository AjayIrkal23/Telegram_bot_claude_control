"""Attacks that should fail: hostile folder names in a root terminal, links and races in root files, replays."""
import asyncio
import json
import os
import subprocess
from pathlib import Path

import pytest

from vpc.common.protocol import VpcError
from vpc.root.verbs import terminals
from vpc.tests.fixtures.rootdevices import PIN
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


@scenario
async def test_a_hostile_folder_name_runs_nothing_as_root(lab):
    async with lab() as it:
        base = it.folder / "work"
        for name in (f"#(touch {it.folder}#PWNED)", "a;", "##(id>x)", "#{pane_pid}", "x\nrow", "-c", "$(touch PWNED)", "`touch PWNED`", "'; touch PWNED; '"):
            there = base / name.replace("/", "_")
            there.mkdir(parents=True)
            made = await it.verb("term.root.new", {"folder": str(there), "cols": 80, "rows": 24})
            await asyncio.sleep(0.3)
            row = next(r for r in await terminals.rows(it.core) if r["id"] == made["id"])
            pid = row["pid"]
            assert os.readlink(f"/proc/{pid}/cwd") == str(there), (name, os.readlink(f"/proc/{pid}/cwd"))
            await it.verb("term.root.close", {"id": made["id"], "everything": True})
        left = [str(p) for p in it.folder.rglob("*PWNED*") if p.is_file()]
        assert not left, left
        subprocess.run(["/usr/bin/tmux", "-S", it.core.config.term_socket, "kill-server"], capture_output=True)


@scenario
async def test_root_files_and_links(lab):
    async with lab() as it:
        home, secret = it.folder / "home", it.folder / "secret"
        home.mkdir()
        secret.mkdir(mode=0o700)
        (secret / "key").write_text("KEY")
        os.chmod(secret / "key", 0o600)
        (home / "link").symlink_to(secret / "key")
        (home / "dirlink").symlink_to(secret)
        await it.verb("rfiles.chmod", {"items": [str(home)], "mode": "0777", "recursive": True, "typed": "home"})
        assert os.stat(secret / "key").st_mode & 0o777 == 0o600 and os.stat(secret).st_mode & 0o777 == 0o700
        with pytest.raises(VpcError):
            await it.verb("rfiles.upload", {"dir": str(home), "name": "link", "size": 3, "mtime": 1, "overwrite": True})
        for name in ("../x", "/etc/x", "..", ".", "", "a\x00b", "a\nb"):
            with pytest.raises((VpcError, ValueError)):
                await it.verb("rfiles.upload", {"dir": str(home), "name": name, "size": 3, "mtime": 1, "overwrite": True})
        await it.verb("rfiles.delete", {"items": [str(home)], "typed": "home"})
        assert (secret / "key").read_text() == "KEY"


@scenario
async def test_replays_and_other_sessions(lab):
    async with lab() as it:
        phone = await it.ready()
        other = await it.ready("other")
        seal = phone.seal(pin=PIN)
        await phone.act("vpc.pair.code", seal=seal)
        await refused(phone.act("vpc.pair.code", seal=seal), "bad_args")                    # the same seal again
        await refused(other.act("vpc.pair.code", seal=phone.seal(pin=PIN)), "bad_args")     # a seal of another session
        await refused(phone.act("vpc.pair.code", seal=phone.seal()), "need_pin")
        await it.admin("lock_all")
        await refused(phone.act("term.root.new", {"cols": 80, "rows": 24}), "locked")
        await refused(phone.act("vpc.pair.code", seal=phone.seal(pin=PIN)), "locked")


@scenario
async def test_twenty_wrong_pins_at_once(lab):
    async with lab() as it:
        phone = await it.ready()
        await phone.act("auth.lock")
        got = await asyncio.gather(*(it.op("unlock", sid=phone.sid, seal=phone.seal(pin=f"99887{n:02d}")) for n in range(20)),
                                   return_exceptions=True)
        codes = [getattr(error, "code", "ok") for error in got]
        print(codes)
        assert codes.count("wrong_pin") <= 4 and "ok" not in codes
        assert len(it.audit("unlock_fail")) >= 5
