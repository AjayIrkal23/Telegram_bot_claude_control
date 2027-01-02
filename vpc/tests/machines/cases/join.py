"""Two PCs on one bot, joined by an invitation (contracts 27; test-machines.md 3, column `joined`): `m` has the app, `m2`
is a plain machine that gets the release. Two PCs with a bot each stand in join_bots.py."""
import asyncio
import hashlib
import os
import re

from vpc.tests.machines import flows, tree
from vpc.tests.machines.case import Case, again, buttons, chat, drawn, keep, pages, says, sh, until
from vpc.tests.machines.flows import HOME, answers, apt, setup

FOLDER = f"{HOME}/Downloads/From Telegram"
SECOND = "studio"
REFRESH = "↻ Refresh"
NEW_TOKEN = "1000001:a-new-made-up-token-of-the-tests-0000"      # the same bot, another secret
BOT_ENV = f"cat {HOME}/.config/claude-rc-bot/bot.env"
NET = "$(ip -o route get 10.0.2.2 | grep -o 'dev [^ ]*' | cut -d' ' -f2)"    # a test machine has no default route
SLOW, FAST = f"tc qdisc add dev {NET} root netem delay 300ms rate 2mbit", f"tc qdisc del dev {NET} root"


def first(world) -> str:
    return world.s.who["pc"]


async def invitation(world) -> str:
    got = await world.d.secret("vpc.pc.invite", {"bot": True, "login": False}, pin=world.s.who["pin"])
    line = (got or {}).get("line", "")
    says(line, r"\Avpc1\.")
    return line


async def second_pc(world, **more) -> None:
    """The second machine gets the release and is set up with the app, on the same bot unless `more` says else."""
    if not world.cache.get("wheels"):
        world.s.files.more.append(await asyncio.to_thread(tree.wheels, world.m2.data["ubuntu"]))
        world.cache["wheels"] = True
    anew = world.cache.pop("there", False)
    if anew:        # "set up anew" (28.6): a removal keeps host, key and PIN, so the first PC knows it for the same one
        await apt(world.m2, "remove docketrun-assist")
    await flows.opened(world, world.m2)
    world.cache["there"] = True
    given = answers(world, name=SECOND, **more)
    if anew:
        del given["pin"]                                        # the one of before stays, and none is taken
    if "invite" in more:
        del given["server"]                                     # the invitation brings it
    await setup(world, m=world.m2, given=given)


async def join_anew(world, slow: bool = False, off: bool = False) -> None:
    """With a new invitation of the first PC. `off`: the first one is off while the second is set up."""
    line = await invitation(world)
    if off:
        await world.m.cut_power()
    if slow:
        await sh(world.m2, SLOW)
    try:
        await second_pc(world, invite=line, from_shared=False, bot={"same": True})
    finally:
        if slow:
            await sh(world.m2, FAST)
    if off:
        await world.m.start()
    await again(world)          # the setup took minutes: the PC has cut the phone that nobody read
    world.cache["joined"] = True


async def once(world) -> None:
    if not world.cache.get("joined"):
        await join_anew(world)


async def rows(world) -> list[dict]:
    return (await world.d.topic("pcs") or {}).get("peers", [])


async def listed(world, _=None) -> None:
    """Both lists name the other PC, the first one has a link to it, and the chat offers it."""
    async def there():
        return [one for one in await rows(world) if one.get("name") == SECOND and one.get("online")]
    try:
        await until(f"{SECOND} online on the list of {first(world)}", there, 150)
    except AssertionError:                  # why: what each of the two says of the other
        keep(world, "not-online.json", {"first": await rows(world), "first journal": await sh(
            world.m, "journalctl -b --no-pager -o short-precise _SYSTEMD_USER_UNIT=vpc-agent.service + "
                     "_SYSTEMD_UNIT=vpc-root.service | tail -60"), "second": await sh(
            world.m2, "vpc status; cat /var/lib/vpc/peers.json /var/lib/vpc/joining.json 2>&1; "
                      "journalctl -b --no-pager -o short-precise | grep -iE 'peer|join' | tail -40")})
        raise
    mine = await rows(world)
    keep(world, "peers.json", mine)
    assert [one.get("name") for one in mine] == [SECOND], f"the list of the first PC: {mine}"
    says(await sh(world.m2, "cat /var/lib/vpc/peers.json"), rf'"name": ?"{first(world)}"')
    page = await chat(world, "/start", first(world), SECOND)
    keep(world, "page.json", page)
    assert any(SECOND in label for label in buttons(page)), f"no button for {SECOND}: {list(buttons(page))}"


async def joined_off(world):
    await join_anew(world, off=True)


async def joined_again(world):
    await once(world)
    await join_anew(world)


async def joined_slow(world):
    await join_anew(world, slow=True)


def locks(found: str) -> int:
    return len(re.findall(r"(?m)^ *\d+ .*\block(_all)?\b", found))


async def locked_both(world):
    await once(world)
    await world.d.unlock(world.s.who["pin"])
    before = locks(await sh(world.m2, "vpc log"))
    await chat(world, "/lock", "Locked")
    return before


async def both_locked(world, before):
    try:
        await world.d.act("settings.list", {"panel": "keyboard"})
    except Exception as error:                  # noqa: BLE001 - a refusal or an ended link: both shut him out
        keep(world, "refused.txt", str(error))
    else:
        raise AssertionError("the first PC still lets his phone in")

    async def there():
        return locks(await sh(world.m2, "vpc log")) > before
    await until("a lock in the log of the second PC", there, 30, 1)


async def unlock(world):
    await world.d.unlock(world.s.who["pin"])


async def new_token(world):
    """On the first PC in the app, on the second with the setup; then the old token stops."""
    await once(world)
    d, pin = world.d, world.s.who["pin"]
    answer = await d.signed("vpc.bot.set", {"take": False}, epoch=d.epoch,
                            seal=d.seal(pin=pin, secret={"token": NEW_TOKEN}))
    d._data(answer)
    await setup(world, "--change", "bot", m=world.m2, given={"bot": {"token": NEW_TOKEN}, "owner": world.s.who["owner"]})
    world.s.telegram.revoke(world.s.who["token"])


async def on_both(world, _):
    for m in (world.m, world.m2):
        says(await sh(m, BOT_ENV), re.escape(f"TELEGRAM_BOT_TOKEN={NEW_TOKEN}"))
    keep(world, "page.json", await chat(world, "/start", first(world), SECOND, seconds=90))


async def file_to_second(world):
    """A file that he sends into the chat, saved on the second PC with its button. A page that was drawn before the link
    to that PC stood does not have it: he presses Refresh then, and it comes within 60 s of the link."""
    await once(world)
    told, owner = world.s.telegram, world.s.who["owner"]
    name, data, since = "for the second PC.bin", os.urandom(50_000), len(told.asked)
    save, refreshed = f"Save on {SECOND}", 0
    told.give(name, data, owner)

    async def question():
        return next((page for page in reversed(pages(told, since)) if REFRESH in buttons(page)), None)

    async def linked():
        return save in buttons(await question()) or \
            any(one.get("name") == SECOND and one.get("online") for one in await rows(world))

    async def button():     # the second PC offers its folder once it has its copy of the question
        nonlocal refreshed
        page = await question()
        if save not in buttons(page) and f"asking {SECOND}" not in page["text"]:
            told.tap(buttons(page)[REFRESH], told.sent[-1]["message_id"], owner)
            refreshed += 1
        return buttons(page).get(save)
    await until("the question where the file goes", question, 60, 1)
    await until(f"{SECOND} online on the list of {first(world)}", linked, 150, 1)
    tapped = await until(f"the button to save on {SECOND}", button, 60, 3)
    keep(world, "refreshed.txt", f"Refresh was pressed {refreshed} times before the button was there.\n")
    since = len(told.asked)
    told.tap(tapped, told.sent[-1]["message_id"], owner)
    await drawn(world, since, "1 file is on", SECOND, what="his tap on Save", seconds=120)
    return name, data


async def only_there(world, got):
    name, data = got
    there = await sh(world.m2, f"sha256sum '{FOLDER}/{name}'")
    keep(world, "saved.txt", there)
    says(there, hashlib.sha256(data).hexdigest())
    here = await sh(world.m, f"ls '{FOLDER}' 2>/dev/null | grep -F '{name}' || true")
    assert not here.strip(), f"the first PC has it too: {here}"


async def taken_off(world):
    await once(world)
    await listed(world)         # "gone" goes only over a link that stands (peers.py `farewell`), and has no retry
    found = [one for one in await rows(world) if one.get("name") == SECOND]
    assert found, f"{SECOND} is not on the list to begin with"
    await world.d.act("vpc.pc.forget", {"host": found[0]["host"]}, pin=world.s.who["pin"])


async def gone_from_both(world, _):
    async def there():
        found = await sh(world.m2, "cat /var/lib/vpc/peers.json 2>/dev/null || echo none")
        return found.strip() and not re.search(rf'"name": ?"{first(world)}"', found)
    await until("the first PC off the list of the second", there, 60)
    mine = await rows(world)
    keep(world, "peers.json", mine)
    assert not [one for one in mine if one.get("name") == SECOND], f"{SECOND} is still listed: {mine}"


async def changed_to_join(world):
    """The second PC is set up alone, and joins afterwards with `--change join`."""
    await second_pc(world)
    world.cache["joined"] = False
    await again(world)
    line = await invitation(world)
    await setup(world, "--change", "join", m=world.m2, given={"invite": line, "from_shared": False})
    await again(world)
    world.cache["joined"] = True
    return await sh(world.m2, "vpc status")


async def joined_later(world, status):
    keep(world, "status.txt", status)
    await listed(world)


CASES: dict[str, Case] = {
    "join": Case(once, listed, needs="two"), "join.off": Case(joined_off, listed, needs="two"),
    "join.again": Case(joined_again, listed, needs="two"), "join.slow": Case(joined_slow, listed, needs="two"),
    "join.files": Case(file_to_second, only_there, needs="two"),
    "join.lock": Case(locked_both, both_locked, unlock, needs="two"),
    "join.token": Case(new_token, on_both, needs="two", breaks=True),
    "join.forget": Case(taken_off, gone_from_both, needs="two", breaks=True),
    "setup.change.join": Case(changed_to_join, joined_later, needs="two", breaks=True),
}
