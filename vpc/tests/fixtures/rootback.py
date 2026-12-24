"""Ways back that have failed, for the tests of what becomes of them later."""

import base64
import json
from pathlib import Path

from vpc.tests.fixtures.rootparts import commands, states

A, B, C = (f"{letter * 8}-1111-4111-8111-111111111111" for letter in "abc")
RELOAD = ["ufw", "reload"]
OLD_A, OLD_B = (
    ["nmcli", "connection", "modify", "--temporary", "uuid", uuid, "ipv4.dns", "9.9.9.9"] for uuid in (A, B)
)


def files(text: str, *paths: Path) -> dict:
    return {str(path): {"b64": base64.b64encode(text.encode()).decode(), "mode": 0o644} for path in paths}


def notes(it) -> list[dict]:
    return [json.loads(path.read_text())["undo"] for path in it.core.config.state_dir.glob("pending-*.json")]


async def change(it, phone, back: dict, devices=(), keep=False, wait="pending") -> str:
    """One change of a verb with this way back; keep: he keeps it, over a new connection."""

    async def verb(rctx, args, secret):
        async def apply():
            pass

        return {"change": await rctx.guard("rev", "Something", 60, devices, apply=apply, undo=back)}

    it.core.areas.verbs["net.dns.set"] = verb
    it.events.clear()
    made = (await phone.act("net.dns.set", {"uuid": "u", "auto": True}))["change"]
    await it.settle(lambda: states(it)[-1:] == [wait])
    if keep:
        await phone.auth()
        await phone.act("change.keep_root", {"id": made["id"]})
        assert states(it)[-1] == "kept"
    return made["id"]


async def failed(it, phone, back: dict, wrong: list[list[str]], devices=()) -> None:
    """A change that was to go back, and these commands of its way back did not work."""
    made = await change(it, phone, back, devices)
    it.answer([{"argv": argv, "rc": 1, "err": "busy"} for argv in wrong])
    await phone.act("change.undo_root", {"id": made})
    assert states(it)[-1] == "failed"
    it.answer([])


async def start_again(it) -> list[list[str]]:
    """What the next start of vpc-root, days later, runs of the ways back."""
    before = len(commands(it))
    it.pass_time(5 * 86400)
    await it.again()
    assert notes(it) == []  # tried once more, and then it is over
    return [argv for argv in commands(it)[before:] if argv[:2] != ["systemctl", "stop"]]
