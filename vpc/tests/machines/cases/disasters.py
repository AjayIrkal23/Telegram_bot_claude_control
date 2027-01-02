"""The disasters of a PC that runs the app (test-machines.md 5): each makes one thing happen on it and asks the machine
what is true afterwards. A PC that cannot be reached is in disasters_away.py, the network and Ubuntu's upgrade in
disasters_line.py, the clock in disasters_clock.py, `no_memory` and `two_devices` in disasters_more.py."""
import re
import time

from vpc.tests.machines.case import Case, again, keep, pause, says, sh, until
from vpc.tests.machines.cases.commands import devices
from vpc.tests.machines.flows import HOME
from vpc.tests.machines.machine import USER

DEMO = f"{HOME}/projects/demo"
DNS = "192.0.2.53"                                      # of the documentation range: nobody answers there
MINE = f"systemctl --user -M {USER}@"


async def terminal(world, mark: str) -> str:
    """A terminal of the app that has written `mark`."""
    term = (await world.d.act("term.new", {"folder": DEMO, "cols": 80, "rows": 24}) or {}).get("id")
    assert term, "no terminal was opened"
    await world.d.act("term.paste", {"id": term, "text": f"echo {mark}-$((6*7))\n"})
    await wrote(world, term, f"{mark}-42")
    return term


async def wrote(world, term: str, text: str) -> None:
    async def there():
        return text in ((await world.d.act("term.history", {"id": term, "lines": 200}) or {}).get("text") or "")
    await until(f"{text} in the terminal", there, 30, 1)


# ---- restart and power cut

async def cut_in_use(world):
    term = await terminal(world, "before-the-cut")
    paired = await devices(world)
    await world.m.cut_power()
    await world.m.start()
    return term, paired


async def all_back(world, got):
    term, paired = got
    found = await sh(world.m, f"systemctl is-active vpc-root; loginctl show-user {USER} -p Linger")
    keep(world, "after.txt", found)
    says(found, r"\Aactive\nLinger=yes")                    # the agent needs nobody to log in
    await again(world, 120)                                 # the page within 2 minutes; PIN and pairing held
    rows = (await world.d.topic("terms") or {}).get("rows", [])
    assert term not in [row.get("id") for row in rows], "a terminal of before the cut is listed"
    offered = (await world.d.act("term.folders", {}) or {}).get("recent", [])
    assert DEMO in offered, f"its folder is not offered: {offered}"
    says(await sh(world.m, "vpc log --verify"), "The log is whole")
    assert await devices(world) == paired


# ---- a changed DNS address without Keep

async def connection(world) -> str:
    found = await sh(world.m, "nmcli -t -f UUID,DEVICE,TYPE connection show --active | grep -m1 ethernet")
    says(found, r"\A[0-9a-f-]{36}:[^:]+:")
    return found


async def dns(world, device: str) -> str:
    return (await sh(world.m, f"nmcli -g IP4.DNS device show {device}")).strip()


async def changed(world):
    uuid, device = (await connection(world)).split(":")[:2]
    before = await dns(world, device)
    await world.d.act("net.dns.set", {"uuid": uuid, "auto": False, "dns": [DNS]})

    async def there():
        return DNS in await dns(world, device)
    await until("the new DNS address", there, 30, 1)
    return device, before, time.monotonic()


async def old_again(world, got, earliest: float = 0):
    device, before, since = got

    async def old():
        return await dns(world, device) == before
    await until("the old DNS address", old, 150, 2)
    took = time.monotonic() - since
    keep(world, "back.txt", f"{before} -> {DNS} -> {before} after {took:.0f} s")
    assert earliest <= took <= 120, f"it went back after {took:.0f} s"


async def after_a_minute(world, got):
    await old_again(world, got, earliest=45)


async def changed_and_killed(world):
    got = await changed(world)
    await sh(world.m, f"{MINE} kill -s KILL vpc-agent; sleep 1; systemctl kill -s KILL vpc-root")
    return got


async def changed_and_cut(world):
    got = await changed(world)
    await world.m.cut_power()
    await world.m.start()
    return got


# ---- the firewall

async def status(world, word: str) -> None:
    async def there():
        return f"Status: {word}" in await sh(world.m, "ufw status")
    await until(f"the firewall {word}", there, 150, 2)


async def on_and_off(world):
    await sh(world.m, "ufw allow 22/tcp")                   # the app wants SSH let in, and so does this test
    await world.d.act("net.firewall.enable", {"on": True})
    await status(world, "active")
    await status(world, "inactive")                         # nobody pressed Keep
    await again(world)                                      # that took over a minute: the PC has cut the phone
    change =((await world.d.act("net.firewall.enable", {"on": True}) or {}).get("change") or {}).get("id")
    assert change, "the second change has no number"
    await status(world, "active")
    await again(world)                                      # Keep counts over a connection opened after the change
    await world.d.act("change.keep_root", {"id": change})
    await pause(75)


async def stays_on(world, _):
    said = await sh(world.m, "ufw status")
    says(said, "Status: active")
    await again(world)
    assert (await world.d.topic("terms") or {}).get("rows") is not None, "the app does not answer"
    keep(world, "firewall.txt", said + "the app answers behind it\n")


# ---- the full disk

async def filled(world):
    await sh(world.m, f"runuser -u {USER} -- sh -c 'echo kept > {DEMO}/old.txt'")
    await sh(world.m, "cat /dev/zero > /var/tmp/vpc-fill 2>/dev/null; sync; true", timeout=900)
    says(await sh(world.m, "df --output=avail / | tail -1"), r"\A\s*0\s*\Z")
    await again(world)                  # filling took minutes: the PC has cut the phone that nobody read
    try:
        await world.d.act("files.upload", {"dir": DEMO, "name": "new.bin", "size": 50_000_000, "mtime": 0,
                                           "overwrite": False})
        said = "the upload began"
    except Exception as error:                              # noqa: BLE001 - what it says is what is asked
        said = str(error)
    await world.d.act("files.delete", {"items": [f"{DEMO}/old.txt"]})
    gone = await sh(world.m, f"test -e {DEMO}/old.txt && echo there || echo gone")
    await sh(world.m, "rm /var/tmp/vpc-fill")
    return said, gone


async def nothing_lost(world, got):
    said, gone = got
    keep(world, "said.txt", said)
    says(said, "(?i)disk is full")
    says(gone, r"\Agone")
    found = await sh(world.m, "for f in /etc/vpc/*.json /var/lib/vpc/*.json; do python3 -m json.tool \"$f\" >/dev/null "
                              "|| echo \"broken $f\"; done; ls /var/lib/vpc/*.json | wc -l")
    says(found, r"\A[1-9]\d*\n")                            # a broken one would stand before the number
    says(await sh(world.m, "vpc log --verify"), "The log is whole")
    await again(world)


# ---- the services killed, the desktop's shell once

async def everything_runs(world) -> None:
    async def there():
        _, out, _ = await world.m.run(f"systemctl is-active vpc-root claude-rc-bot; {MINE} is-active vpc-agent; "
                                      "pgrep -xc vpc-door")
        return re.match(r"active\nactive\nactive\n[1-9]", out)
    await until("root, bot, agent and door", there, 90, 2)


async def killed(world):
    term = await terminal(world, "before-the-kills")
    await sh(world.m, "vpc lock")
    for _ in range(5):
        await everything_runs(world)
        await sh(world.m, f"systemctl kill -s KILL vpc-root; {MINE} kill -s KILL vpc-agent; pkill -KILL -x vpc-door; "
                          "systemctl kill -s KILL claude-rc-bot")
        await pause(3)
    await everything_runs(world)
    await sh(world.m, f"pkill -KILL -u {USER} -x gnome-shell")
    return term


async def all_there(world, term):
    await everything_runs(world)
    await again(world, unlock=False)
    try:
        await world.d.act("term.history", {"id": term, "lines": 10})
    except Exception as error:                              # noqa: BLE001 - however it says no
        keep(world, "refused.txt", str(error))
    else:
        raise AssertionError("after the kills a phone that has not unlocked is let in")
    await world.d.unlock(world.s.who["pin"])
    await wrote(world, term, "before-the-kills-42")         # terminals go on

    async def screen():
        rows = await world.d.topic("monitors")              # nobody is logged in: none at all
        return bool(rows) if world.m.column.endswith("x11") else rows == []
    await until("the screen as it is after the shell died", screen, 90, 3)


CASES: dict[str, Case] = {
    "disaster.power_cut": Case(cut_in_use, all_back, breaks=True),
    "disaster.change_not_kept": Case(changed, after_a_minute, breaks=True),
    "disaster.change_not_kept_killed": Case(changed_and_killed, old_again, breaks=True),
    "disaster.change_not_kept_power": Case(changed_and_cut, old_again, breaks=True),
    "disaster.firewall": Case(on_and_off, stays_on, breaks=True),
    "disaster.disk_full": Case(filled, nothing_lost, breaks=True),
    "disaster.services_killed": Case(killed, all_there, breaks=True),
}
