"""`join.bots` (test-machines.md 3): two PCs, each with a bot of its own, joined by an invitation (contracts 26.6, 27.7).
Each chat shows its own PC alone, "Lock everything" reaches the other one over the link, and taking it off counts for
both."""
import re

from vpc.tests.machines.case import Case, again, buttons, chat, keep, pages, says, sh, until
from vpc.tests.machines.cases.join import SECOND, first, gone_from_both, invitation, locks, rows, second_pc
from vpc.tests.machines.flows import OTHER_TOKEN


async def start_page(told, owner: int) -> dict:
    """/start as it stands when the PCs have answered: the page that says "asking" has no buttons to look at yet."""
    since = len(told.asked)
    told.say("/start", owner)

    async def settled():
        found = pages(told, since)
        return found[-1] if found and "◐" not in found[-1].get("text", "") and buttons(found[-1]) else None
    return await until("the first page of the chat", settled, 60, 1)


async def own_bots(world):
    line = await invitation(world)
    other = world.s.telegram.bot(OTHER_TOKEN)           # its own messages, board and long poll
    other.started.add(world.s.who["owner"])             # he has tapped Start in it
    await second_pc(world, invite=line, from_shared=False, bot={"token": OTHER_TOKEN})
    world.cache["joined"] = False                       # for the next case this is not the joined pair it knows
    await again(world)
    return other


async def joined_apart(world, other):
    async def there():
        return [one for one in await rows(world) if one.get("name") == SECOND and one.get("online")]
    await until(f"{SECOND} online on the list of {first(world)}", there, 150)
    says(await sh(world.m2, "cat /var/lib/vpc/peers.json"), rf'"name": ?"{first(world)}"')
    mine = await start_page(world.s.telegram, world.s.who["owner"])
    theirs = await start_page(other, world.s.who["owner"])
    await world.d.unlock(world.s.who["pin"])
    before = locks(await sh(world.m2, "vpc log"))
    locked = await chat(world, "/lock", "Locked", SECOND)

    async def shut():
        return locks(await sh(world.m2, "vpc log")) > before
    await until("a lock in the log of the second PC", shut, 30, 1)
    await again(world)
    keep(world, "chats.json", {"the first bot": mine, "the second bot": theirs, "lock everything": locked})
    for page, own, stranger in ((mine, first(world), SECOND), (theirs, SECOND, first(world))):
        assert own in page["text"], f"the chat of {own}'s bot shows another PC: {page['text']}"
        named = [label for label in buttons(page) if re.search(rf"\b{stranger}\b", label)]
        assert not named, f"a button leads to {stranger}, which another bot serves: {named}"
    await world.d.act("vpc.pc.forget", {"host": (await rows(world))[0]["host"]}, pin=world.s.who["pin"])
    await gone_from_both(world, None)


CASES: dict[str, Case] = {"join.bots": Case(own_bots, joined_apart, needs="two", breaks=True)}
