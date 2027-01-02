"""The network pulled while a file is on its way, and every package of Ubuntu upgraded while the app runs
(test-machines.md 5). A machine's line is its cable, so Wi-Fi off is not a case of its own here."""
import asyncio
import hashlib
import os
import time

from vpc.tests.data.transfer.onmachine import MINE
from vpc.tests.machines.case import Case, again, keep, pause, says, sh
from vpc.tests.machines.cases.disasters import everything_runs, terminal
from vpc.tests.machines.cases.disasters_away import figures
from vpc.tests.machines.cases.transfers import address, digest, put, total
from vpc.tests.machines.machine import USER

FOLDER, FILE = "/home/tester/vpc cases/away", "away.bin"
AWAY = 300                                              # five minutes without a network
CORE = "systemd libc6 python3.10 openssl libssl3 network-manager tmux git dbus policykit-1"
APT = ("DEBIAN_FRONTEND=noninteractive apt-get -y -o DPkg::Lock::Timeout=600 -o Dpkg::Options::=--force-confold "
       "{words} >/var/tmp/vpc-upgrade.log 2>&1; rc=$?; cat /var/tmp/vpc-upgrade.log; exit $rc")


# ---- the network pulled

async def line(world, up: bool) -> None:
    await world.m.qmp("set_link", name="n0", up=up)


async def pulled_mid_file(world):
    says(await sh(world.m, f"mkdir -p '{FOLDER}' && echo made", USER), "made")
    data = os.urandom(8 << 20)
    before = await figures(world)
    first = await address(world, MINE, FOLDER, FILE, data)
    sending = asyncio.ensure_future(put(world, first["url"], data, 0, total(data), pause=1))     # half a minute long
    await pause(8)
    await line(world, False)
    try:
        await pause(AWAY)
    finally:
        await line(world, True)
    sending.cancel()                                    # whatever the page's request has come to by now
    await asyncio.wait({sending})
    began = time.monotonic()
    await again(world, 30)                              # the links are back within 30 s of the network
    took = time.monotonic() - began
    second = await address(world, MINE, FOLDER, FILE, data)
    said = await put(world, second["url"], data[second["offset"]:], second["offset"], total(data))
    return data, took, second["offset"], said, before


async def went_on(world, got):
    data, took, offset, said, before = got
    sha, owner = await digest(world, f"{FOLDER}/{FILE}", USER)
    after = await figures(world)
    keep(world, "away.json", {"back after (s)": round(took), "went on at": offset, "of": len(data), "end": said,
                              "before": before, "after": after})
    assert 0 < offset < len(data), f"the file did not go on at its byte: it went on at {offset} of {len(data)}"
    assert str(said.get("saved", "")).endswith(FILE), f"the end of the file: {said}"
    assert (sha, owner) == (hashlib.sha256(data).hexdigest(), USER), "what arrived is not what was sent"
    for name, was in before.items():
        assert after[name]["restarts"] == was["restarts"], f"{name} was started anew"


# ---- Ubuntu's own upgrade of all packages

async def upgraded(world):
    says(await sh(world.m, "apt-get --version"), r"\Aapt ")
    world.m.internet = True                             # Ubuntu's own archive; the stand-ins keep their names
    await world.m.shutdown()
    await world.m.start()
    await again(world, 180)
    await sh(world.m, "apt-get -q update", timeout=900)
    said = []
    # What the archive has newer today may not touch the app at all, so what it rests on is put in anew as well.
    for words in ("--with-new-pkgs upgrade", f"install --reinstall {CORE}"):
        log = await sh(world.m, APT.format(words=words), timeout=3000)
        keep(world, f"{words.split()[0].strip('-')}.log", log)
        said.append(next((row for row in log.splitlines() if " upgraded, " in row), ""))
    rc, _, _ = await world.m.run("test -f /var/run/reboot-required")
    if rc == 0:                                         # it asks for a restart
        await world.m.shutdown()
        await world.m.start()
    return said, rc == 0


async def runs_on(world, got):
    counts, restarted = got
    says(counts[-1], r"[1-9]\d* reinstalled")           # else nothing was tried
    await everything_runs(world)
    await again(world, 180)
    term = await terminal(world, "after-the-upgrade")
    live = await world.d.topic("live") or {}
    said = await sh(world.m, "vpc log --verify; journalctl -b -p err --no-pager | grep -i vpc | tail -20 || true")
    keep(world, "after.json", {"apt": counts, "a restart was asked for": restarted, "terminal": term,
                               "up since (s)": live.get("uptime_s"), "said": said})
    says(said, "The log is whole")
    assert live.get("uptime_s"), "the app does not answer after the upgrade"


CASES: dict[str, Case] = {
    "disaster.network_away": Case(pulled_mid_file, went_on, breaks=True, limit=900),
    "disaster.apt_upgrade": Case(upgraded, runs_on, breaks=True, limit=3600),
}
