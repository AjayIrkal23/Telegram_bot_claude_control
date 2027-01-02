"""One bot on two PCs (contracts 26; test-machines.md 3, column `joined`): every tap is done once, and what it draws is
of the PC that it names. The two PCs are those of join.py."""
import json
import random

from vpc.tests.machines.case import Case, buttons, chat, keep, pages, pause, says, sh, until
from vpc.tests.machines.cases.join import SECOND, first, once
from vpc.tests.machines.flows import HOME
from vpc.tests.machines.machine import USER

TAPS = 100
ALIVE = f"cat {HOME}/.local/state/claude-rc-bot/alive.json"


async def marked(world) -> int:
    """Each PC gets a project that only it has, so that a page shows whose it is; answers the id of the panel."""
    await once(world)
    for m, name in ((world.m, first(world)), (world.m2, SECOND)):
        await sh(m, f"runuser -u {USER} -- mkdir -p {HOME}/projects/from-{name}")
    await chat(world, "/start", first(world), SECOND)
    sent = world.s.telegram.sent
    assert sent, "the chat has no panel"
    return sent[-1]["message_id"]


async def tap(world, panel: int, name: str) -> str:
    """The projects of the PC `name` (views.py: a name of up to 12 bytes stands in the button as it is)."""
    told = world.s.telegram
    since = len(told.asked)
    ident = str(told.tap(f"l:{name}:0", panel, world.s.who["owner"]))
    other = first(world) if name == SECOND else SECOND

    async def drawn():
        return next((page for page in pages(told, since)
                     if any(f"from-{name}" in label for label in buttons(page))), None)
    page = await until(f"the projects of {name}", drawn, 60, 1)
    assert not any(f"from-{other}" in label for label in buttons(page)), f"folders of {other} on the page of {name}"
    return ident


def answers_to(world, ident: str) -> int:
    return sum(1 for one in world.s.telegram.answered if one.get("callback_query_id") == ident)


async def each_once(world, idents: list[str]) -> None:
    await pause(20)                             # a second listener would answer late
    counted = {ident: answers_to(world, ident) for ident in idents}
    keep(world, "answered.json", counted)
    wrong = {ident: count for ident, count in counted.items() if count != 1}
    assert idents and not wrong, f"taps not answered exactly once: {wrong}"


async def moved(world):
    panel = await marked(world)
    return [await tap(world, panel, name) for name in (SECOND, first(world), SECOND, first(world))]


async def listener(world) -> tuple[tuple, tuple]:
    """(the machine and name of the PC that listens, those of the other one), as their signs of life say."""
    both = [(world.m, first(world)), (world.m2, SECOND)]
    said = [json.loads(await sh(m, ALIVE) or "{}").get("listening") for m, _ in both]
    assert sorted(map(bool, said)) == [False, True], f"who listens: {dict(zip((n for _, n in both), said))}"
    return (both[0], both[1]) if said[0] else (both[1], both[0])


async def cut_in_a_tap(world):
    """The listener loses its power while it has a tap for the other PC in hand."""
    panel = await marked(world)
    (leads, leader), (_, other) = await listener(world)
    told = world.s.telegram
    since = len(told.asked)
    ident = str(told.tap(f"l:{other}:0", panel, world.s.who["owner"]))
    await leads.cut_power()

    async def drawn():
        return next((page for page in pages(told, since)
                     if any(f"from-{other}" in label for label in buttons(page))), None)
    await until(f"the projects of {other} while {leader} is off", drawn, 120, 2)
    await leads.start()
    await pause(45)                             # it is back, and must not do the tap again
    return [ident]


async def hundred(world):
    panel, chance = await marked(world), random.Random(7)
    return [await tap(world, panel, chance.choice((first(world), SECOND))) for _ in range(TAPS)]


async def all_hundred(world, idents):
    says(str(len(idents)), rf"\A{TAPS}\Z")
    await each_once(world, idents)


CASES: dict[str, Case] = {
    "bot.move": Case(moved, each_once, needs="two"),
    "bot.takeover": Case(cut_in_a_tap, each_once, needs="two", breaks=True),
    "bot.once": Case(hundred, all_hundred, needs="two"),
}
