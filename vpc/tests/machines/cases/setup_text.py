"""`setup.text`: he logs in over ssh and answers the setup in his terminal, question by question (adding-a-pc.md 3.10)."""
import asyncio
import re
import time

from vpc.tests.machines import flows, image
from vpc.tests.machines.case import Case, alone, keep
from vpc.tests.machines.flows import works
from vpc.tests.machines.machine import USER
from vpc.tests.machines.remote import SSH, key

SILENCE, ENDS = 300, 1500                     # seconds: without a word, and for the whole setup


def rules(world) -> list[tuple[str, str]]:
    """(what the last line asks, what he types)"""
    who = world.s.who
    return [
        (r"(?i)(\[sudo[^\]]*\][^\n]*password[^\n]*|password):\s*$", image.password()),
        (r"Invitation, or Enter for your first PC[^\n]*:\s*$", ""),
        (r"(^|\n)Name( \[[^\]\n]*\])?:\s*$", who["pc"]),
        (r"Choose a number( \[\d+\])?:\s*$", ""),
        (r"Line of your server, an address, or a number[^\n]*:\s*$", world.s.line),
        (r"Token of the bot[^\n]*:\s*$", who["token"]),
        (r"Your Telegram number:\s*$", str(who["owner"])),
        (r"Is that somebody else\? y/N\s*$", "n"),
        (r"Numbers to keep, or folders separated by commas[^\n]*:\s*$", ""),
        (r"PIN, or Enter to set it later on the phone( again)?:\s*$", who["pin"]),
        (r"Install\? y/N, or the number of a part to change it:\s*$", "y"),
        (r"again\? y/N\s*$", "n"),
        (r"(y/N|Y/n)\s*$", ""),               # every other yes or no: what is proposed
    ]


async def converse(argv: list[str], asked: list, on_link) -> tuple[int | None, str]:
    """(exit code, what was on the screen). None: it went silent. `on_link` gets the word of the /start link once."""
    proc = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.STDOUT)
    said, done, linked, ends = "", 0, False, time.monotonic() + ENDS
    try:
        while time.monotonic() < ends:
            chunk = await asyncio.wait_for(proc.stdout.read(4096), SILENCE)
            if not chunk:
                break
            said += chunk.decode(errors="replace").replace("\r", "")
            if not linked and (link := re.search(r"start=(setup-[\w-]+)", said)):
                linked = True
                await on_link(link[1])
            typed = next((typed for pattern, typed in asked if re.search(pattern, said[done:])), None)
            if typed is not None:
                done = len(said)
                await asyncio.sleep(0.3)      # the echo of the terminal is off by now
                proc.stdin.write(typed.encode() + b"\n")
                await proc.stdin.drain()
        return await asyncio.wait_for(proc.wait(), 60), said
    except asyncio.TimeoutError:
        return None, said
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


async def answered(world):
    port = getattr(world.m, "port", None)
    assert isinstance(port, int), "the machine has no ssh port"
    await flows.opened(world)
    public = key().with_suffix(".pub").read_text().strip()
    await world.m.run(f"install -d -o {USER} -g {USER} -m 700 /home/{USER}/.ssh && echo '{public}' >> "
                      f"/home/{USER}/.ssh/authorized_keys && chown {USER}:{USER} /home/{USER}/.ssh/authorized_keys")

    async def start(word):
        world.s.telegram.say(f"/start {word}", user=world.s.who["owner"])
    argv = ["ssh", "-tt", "-i", str(key()), "-p", str(port), *SSH, f"{USER}@127.0.0.1", "docketrun-assist-setup"]
    return await converse(argv, rules(world), start)


async def set_up(world, got):
    code, said = got
    secrets = (world.s.who["token"], world.s.who["pin"], world.s.line, image.password())
    shown = [n for n, secret in enumerate(secrets) if secret in said]
    for secret in secrets:
        said = said.replace(secret, "(hidden)")
    keep(world, "terminal.txt", said)
    assert code == 0, f"the setup in the terminal ended with {code}: {said[-600:]}"
    assert not shown, f"a secret stood on the screen (number {shown} of token, PIN, line, password)"
    keep(world, "lines.json", await works(world))


CASES: dict[str, Case] = {"setup.text": alone(answered, set_up, limit=1800)}
