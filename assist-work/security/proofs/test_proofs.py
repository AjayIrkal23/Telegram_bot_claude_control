"""Proofs of the security review, on a copy of the tree: own sockets in fresh folders, recorded commands, nothing real."""
import asyncio
import base64
import json
import sys

import aiohttp
import pytest
from test_agent_core_world import World

from vpc.root import undo
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve, record, states  # noqa: F401


def test_four_addresses_keep_the_owner_out():
    async def run():
        async with World() as w:
            for address in range(4):
                for port in range(8):
                    await w.socket(addr=f"203.0.113.{address}:{1000 + port}")
            try:
                await w.socket(addr="198.51.100.7:1")
            except aiohttp.WSServerHandshakeError as error:
                print("the owner gets", error.status)
                assert error.status == 503
                return
            raise AssertionError("the owner got in")
    asyncio.run(run())


@scenario
async def test_an_undo_that_failed_once_overwrites_later_changes_days_after(lab, monkeypatch):
    """rfiles of the way back: hosts/firewall files of an old change come back at the next start, over newer ones."""
    monkeypatch.setattr(undo, "PAUSE", 0)
    restored = []
    async with lab(answers=[{"argv": ["ufw", "reload"], "rc": 1, "err": "busy"}]) as it:
        monkeypatch.setattr(type(it.core.runner), "restore", lambda self, path, b64, mode: restored.append(base64.b64decode(b64)))
        phone = await it.ready()

        async def verb(rctx, args, secret):
            async def apply():
                pass
            files = {"/etc/ufw/user.rules": {"b64": base64.b64encode(b"rules of monday").decode(), "mode": 0o640}}
            return {"change": await rctx.guard("rev", "Firewall rule 22/tcp", 60, (), None, apply,
                                               {"files": files, "run": [["ufw", "reload"]]})}
        it.core.areas.verbs["net.firewall.rule"] = verb
        change = (await phone.act("net.firewall.rule", {"op": "allow", "port": 8080, "proto": "tcp"}))["change"]
        await it.settle(lambda: states(it)[-1:] == ["pending"])
        await phone.act("change.undo_root", {"id": change["id"]})
        assert states(it)[-1] == "failed"
        print("restored on monday:", restored)
        restored.clear()
        it.answer([])
        it.pass_time(5 * 86400)                 # days in which he changes the rules by hand or in the app
        phone = await it.ready("phone")
        answer = await phone.act("net.firewall.rule", {"op": "allow", "port": 8443, "proto": "tcp"})
        await it.settle(lambda: states(it)[-1:] == ["pending"])
        await phone.auth()
        await phone.act("change.keep_root", {"id": answer["change"]["id"]})
        assert states(it)[-1] == "kept"         # a newer change is kept, while the old notes still lie there
        print("notes left:", [p.name[:8] for p in it.core.config.state_dir.glob("pending-*.json")])
        restored.clear()
        await it.again()
        await asyncio.sleep(0.1)
        print("restored at the start on saturday:", restored)
        assert restored == [b"rules of monday"]


@scenario
async def test_what_a_stranger_says_of_his_network(lab):
    """The server in between writes the address of the visitor: it says that a stranger sits where the phone is."""
    async with lab() as it:
        phone = await it.ready()
        asking = Asking(it)
        asking.phone.addr = phone.addr
        await asking.ask()
        await it.settle(lambda: any("wants to control" in t for t in it.telegram.texts()))
        text = next(t for t in it.telegram.texts() if "wants to control" in t)
        print(text)
        assert ", same network as your phone" in text
