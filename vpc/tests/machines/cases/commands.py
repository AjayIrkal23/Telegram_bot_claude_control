"""Every command of `vpc` and of the chat (test-machines.md 3), on the PC with the app: what it prints or draws, and
what is true afterwards."""
import re

from vpc.tests.machines.case import Case, buttons, chat, drawn, keep, pages, says, sh, until
from vpc.tests.machines.cases.join import BOT_ENV, NEW_TOKEN
from vpc.tests.machines.machine import USER

LOCKED_TRY = ("settings.list", {"panel": "keyboard"})       # something that only an unlocked device may ask


async def devices(world) -> int:
    found = re.search(r"(\d+) paired\.", await sh(world.m, "vpc devices"))
    assert found, "vpc devices does not say how many are paired"
    return int(found[1])


async def shut_out(world) -> str:
    """Why his phone is refused now; a case fails when it is not."""
    try:
        await world.d.act(*LOCKED_TRY)
    except Exception as error:                  # noqa: BLE001 - a refusal or an ended link: both shut him out
        return str(error) or type(error).__name__
    raise AssertionError("his phone is still let in")


def printed(command: str, pattern: str, **more) -> Case:
    """A command that only tells something."""
    async def do(world):
        return await sh(world.m, command)

    async def proof(world, found):
        keep(world, "printed.txt", found)
        says(found, pattern)
    return Case(do, proof, **more)


async def on_pc(world) -> None:
    """A command opens a page of the PC he is on (`test_flows.py`), so first he taps it on the first page."""
    told, name = world.s.telegram, world.s.who["pc"]
    since = len(told.asked)
    told.say("/start", world.s.who["owner"])

    async def button():     # the first page says "asking …" without a button until the PC has answered
        return next((sent for page in pages(told, since) for label, sent in buttons(page).items() if name in label), None)
    data = await until("the button of the PC", button, 40, 1)
    since = len(told.asked)
    told.tap(data, told.sent[-1]["message_id"], world.s.who["owner"])
    await drawn(world, since, name, what="his tap on the PC")


def chat_page(command: str, *needles: str, button: str = "", on: bool = False) -> Case:
    """`needles` stand only in the finished page, not in the one that says it is asking."""
    async def do(world):
        if on:
            await on_pc(world)
        return await chat(world, command, *needles)

    async def proof(world, page):
        keep(world, "page.json", page)
        for needle in needles:
            says(page.get("text", ""), re.escape(needle))
        assert not button or button in buttons(page), f"no button {button!r} on the page"
    return Case(do, proof)


async def lock(world):
    await world.d.act(*LOCKED_TRY)
    return await sh(world.m, "vpc lock")


async def locked(world, said):
    says(said, "Locked")
    keep(world, "refused.txt", await shut_out(world))


async def unlock(world):
    await world.d.unlock(world.s.who["pin"])


async def turned_off(world):
    return await sh(world.m, "vpc off")


async def is_off(world, said):
    says(said, "Off")
    status = await sh(world.m, "vpc status")
    keep(world, "status.txt", status)
    says(status, r"off \(sudo vpc on\)")
    await shut_out(world)


async def turned_on(world):
    await sh(world.m, "vpc off")
    return await sh(world.m, "vpc on")


async def is_on(world, said):
    status = await sh(world.m, "vpc status")
    keep(world, "status.txt", said + status)
    says(status, r"Assist: +on\b")


async def pair(world):
    from vpc.tests.machines.device import Device
    before = await devices(world)
    said = await sh(world.m, "vpc pair")
    code = re.search(r"(?m)^ {4}([A-Z0-9 ]{20,})$", said)
    assert code, f"vpc pair printed no code: {said[:300]!r}"
    second = Device(world.s, world.s.who["host"])
    await second.__aenter__()
    try:
        await second.pair(code[1].replace(" ", ""))
        await second.unlock(world.s.who["pin"])
    finally:
        await second.__aexit__(None, None, None)
    return before


async def paired(world, before):
    now = await devices(world)
    keep(world, "devices.txt", f"{before} -> {now}")
    assert now == before + 1, f"{before} devices before, {now} after"


async def new_pin(world):
    return await sh(world.m, "printf '735901\\n735901\\n' | vpc pin 2>&1")


async def pin_holds(world, said):
    keep(world, "said.txt", said)
    says(said, "The PIN is set")
    try:
        await world.d.unlock(world.s.who["pin"])
    except Exception:                           # noqa: BLE001 - the old PIN is refused, however it is said
        await world.d.unlock("735901")
        return
    raise AssertionError("the old PIN still unlocks")


async def remove(world):
    await world.d.act(*LOCKED_TRY)
    found = re.search(r"(?m)^(\S+) +[\"']", await sh(world.m, "vpc devices"))      # a name with ' is quoted with "
    assert found, "vpc devices names no device"
    return await sh(world.m, f"vpc remove {found[1]}")


async def removed(world, said):
    says(said, "Removed")
    keep(world, "refused.txt", await shut_out(world))


async def web_login(world):
    return await sh(world.m, "printf 'ajay\\nonly-for-a-test-machine-1\\nonly-for-a-test-machine-1\\n' | vpc login 2>&1")


async def login_set(world, said):
    keep(world, "said.txt", said)
    says(said, "The web login is set")
    says(await sh(world.m, "vpc status"), r"web login: +set")


async def login_off(world):
    await sh(world.m, "vpc login off")
    says(await sh(world.m, "vpc status"), r"web login: +(off|not set)")


async def setup(world):
    # a PC that no setup has run on: the program says so, which shows that the command starts it
    return (await world.m.run(f"env SUDO_USER={USER} vpc setup --change name 2>&1"))[1]


async def installer_started(world, said):
    keep(world, "said.txt", said)
    says(said, "is not set up on this PC")


async def new_token(world):
    """`vpc bot` asks for the token; without a terminal it reads it from the line that is piped in."""
    return await sh(world.m, f"printf '%s\\n' '{NEW_TOKEN}' | vpc bot 2>&1", timeout=180)


async def token_set(world, said):
    keep(world, "said.txt", said)
    says(said, "runs with this token now")
    says(await sh(world.m, BOT_ENV), re.escape(f"TELEGRAM_BOT_TOKEN={NEW_TOKEN}"))
    await chat(world, "/start", world.s.who["pc"], seconds=90)          # the bot started anew


async def chat_locks(world):
    await world.d.act(*LOCKED_TRY)
    return await chat(world, "/lock", "Locked")


async def chat_locked(world, page):
    keep(world, "page.json", page)
    says(page.get("text", ""), re.escape(world.s.who["pc"]))
    await shut_out(world)


CASES: dict[str, Case] = {
    "cmd.vpc.status": printed("vpc status", r"PIN: +set[\s\S]*paired devices: +[1-9][\s\S]*links to the server: +[1-9]"),
    "cmd.vpc.devices": printed("vpc devices", r"[1-9]\d* paired\."),
    "cmd.vpc.log": printed("vpc log --verify", r"The log is whole: [1-9]\d* lines\."),
    "cmd.vpc.lock": Case(lock, locked, unlock),
    "cmd.vpc.off": Case(turned_off, is_off, breaks=True), "cmd.vpc.on": Case(turned_on, is_on, breaks=True),
    "cmd.vpc.pair": Case(pair, paired, breaks=True), "cmd.vpc.pin": Case(new_pin, pin_holds, breaks=True),
    "cmd.vpc.remove": Case(remove, removed, breaks=True), "cmd.vpc.login": Case(web_login, login_set, login_off),
    "cmd.vpc.setup": Case(setup, installer_started), "cmd.vpc.bot": Case(new_token, token_set, breaks=True),
    "cmd.chat.start": chat_page("/start", "benchbox"),
    "cmd.chat.projects": chat_page("/projects", "Projects", "folders", button="demo", on=True),
    "cmd.chat.sessions": chat_page("/sessions", "Sessions", on=True),
    "cmd.chat.status": chat_page("/status", "Status", "benchbox"),
    "cmd.chat.guard": chat_page("/guard", "Face Guard is not set up"),
    "cmd.chat.lock": Case(chat_locks, chat_locked, unlock),
}
