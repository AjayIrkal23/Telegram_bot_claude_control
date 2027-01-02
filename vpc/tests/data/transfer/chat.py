"""Files both ways through the chat of the stand-ins (contracts 22.4, 22.5), run by cases/transfers.py: he sends a file
to the bot of the machine and taps a folder; the PC sends one into the chat."""
import hashlib
import os

from vpc.tests.data.transfer.onmachine import MINE, fixture, fresh
from vpc.tests.machines.case import buttons, drawn, keep, sh, until
from vpc.tests.machines.cases.overview import job, topic

FOLDER = "/home/tester/Downloads/From Telegram"


async def to_chat(world):
    top = await fixture(world, MINE, "to_chat")
    world.s.telegram.say("/start", world.s.who["owner"])
    since = len(world.s.telegram.asked)
    answer = await world.d.act("files.to_chat", {"items": [f"{top}/src/plain.txt"]})
    await job(world, answer, 120)
    return since


async def to_chat_proof(world, since):
    sent = [value for _, method, args in world.s.telegram.asked[since:] if method in ("senddocument", "sendmediagroup")
            for value in args.values() if isinstance(value, bytes)]
    keep(world, "sent.json", {"files": len(sent), "bytes": [len(one) for one in sent]})
    assert sent == [b"hello vpc\n" * 100], "the chat did not get the file"


async def from_chat(world, name: str, data: bytes) -> None:
    """He sends a file to the bot and taps the first folder, From Telegram."""
    telegram, owner = world.s.telegram, world.s.who["owner"]
    since = len(telegram.asked)
    telegram.give(name, data, owner)
    page = await drawn(world, since, "Where to?", what="a document", seconds=40)
    telegram.tap(next(sent for sent in buttons(page).values() if sent.endswith(":in")),
                 telegram.sent[-1]["message_id"], owner)


async def arrives(world):
    await fresh(world)
    data, name = os.urandom(100_000), "from the chat.bin"
    await from_chat(world, name, data)

    async def came():
        rows = (await topic(world, "transfers"))["rows"]
        return next((row for row in rows if row["name"] == name and row["via"] == "chat"
                     and row["state"] == "done"), None)
    return name, data, await until("the file of the chat stands in the list", came, 60, 2)


async def arrives_proof(world, got):
    name, data, row = got
    said = await sh(world.m, f"cd '{FOLDER}' && sha256sum '{name}' && stat -c %U '{name}'", "tester")
    keep(world, "row.json", {"the list": row, "system": said})
    assert said.split()[0] == hashlib.sha256(data).hexdigest() and said.split()[-1] == "tester"
    assert row["size"] == len(data) and row["dir"] == "up"
