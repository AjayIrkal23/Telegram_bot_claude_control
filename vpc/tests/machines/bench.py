"""The machines of one column as the cases see them: the stand-ins, the machine from its snapshot and his phone, made
when a case needs them and thrown away when a case has spoiled them."""
import asyncio
import time
from pathlib import Path

from vpc.tests.machines import places, standin, tree
from vpc.tests.machines.case import World, again
from vpc.tests.machines.device import Device
from vpc.tests.machines.machine import USER, Machine, column_data, image

FIRST, SECOND = "22.04-x11", "26.04-wayland"     # the two PCs of the column `joined`


def described(column: str) -> str | None:
    """Why no machine of this column can run, or None."""
    name = FIRST if column == "joined" else column
    if not (Path(__file__).resolve().parent / "images" / f"{name}.json").is_file():
        return f"no image is described for {column}: it is not tried"
    if not image(name).is_file():
        return f"there is no image of {name}: python vpc/tests/machines/image.py rebuild {name}"
    return None


async def pair_code(m) -> str:
    """What `sudo vpc pair` would show, asked of vpc-root in the machine."""
    rc, out, error = await m.run("cd /tmp && /usr/bin/python3 -I -B -c 'import sys; sys.path.insert(0, \"/opt/vpc\")\n"
                                 "from vpc.root import cli; print(cli.admin(\"pair\")[\"code\"])'")
    if rc:
        raise RuntimeError(f"no code: {error.strip()[-500:]}")
    return out.strip().split("\n")[-1]


async def settle(m, s) -> None:
    """The machine trusts Pebble, and every part of ours starts anew with the names of the stand-ins in place."""
    await s.prepare(m)
    rc, out, error = await m.run("systemctl restart vpc-root claude-rc-bot", timeout=120)
    if not rc:
        rc, out, error = await m.run("systemctl --user restart vpc-agent", user=USER, timeout=150)
    if rc:
        raise RuntimeError(f"the services did not start in the machine: {(out + error).strip()[-1000:]}")


async def phone(m, s, seconds: float = 120, host: str | None = None) -> Device:
    """Paired and unlocked, once the door has its certificate. `host`: the PC's own address, else the one that the
    snapshot was set up with."""
    host, end, why = host or s.who["host"], time.monotonic() + seconds, None
    while time.monotonic() < end:
        device = Device(s, host)
        await device.__aenter__()
        try:
            await device.pair(await pair_code(m))
            await device.unlock(s.who["pin"])
            return device
        except Exception as error:          # the certificate is not there yet, or no link
            why = error
            await device.__aexit__(None, None, None)
            await asyncio.sleep(3)
    raise RuntimeError(f"his phone did not get in within {seconds:.0f} s: {why!r}")


class Bench:
    def __init__(self, column: str, out: Path, fresh: bool = False):
        self.column, self.out, self.fresh = column, Path(out), fresh
        self.first = FIRST if column == "joined" else column
        self.needs = self.s = self.m = self.m2 = self.d = None
        self.cache: dict = {}
        self.taken: list = []

    @property
    def starved(self) -> bool:
        return any(m is not None and m.starved for m in (self.m, self.m2))

    async def world(self, case, out: Path) -> World:
        own = case.needs == "deb" and case.breaks          # not the machine that the parts of the setup share
        if self.m is None or self.needs != case.needs or own:
            await self.drop()
            try:
                await self._make(case.needs)
            except BaseException:
                await self.drop()
                raise
            return World(self.m, self.s, self.d, out, self.m2, None, self.cache)
        world = World(self.m, self.s, self.d, out, self.m2, None, self.cache)
        if self.d:                  # a phone that nobody read for half a minute was cut by the PC: a new line for each row
            await again(world)
        return world

    async def _make(self, needs: str) -> None:
        self.needs, self.cache = needs, {}
        folder = self.out / "run" / f"{self.column}-{id(self)}"
        self.s = standin.Standins(folder, column_data(self.first)["ubuntu"])
        await self.s.__aenter__()
        with_app = needs in ("tree", "two")
        base = await tree.snapshot(self.first) if with_app and not self.fresh else None
        if needs == "two":
            self.taken = await places.Places().take(2)         # both in one step, or none
        first = self.taken[0] if self.taken else None
        self.m = await Machine(self.first, self.s.forwards, base, place=first).__aenter__()
        if needs == "two":                                     # the second joins with an invitation: its case sets it up
            self.m2 = await Machine(SECOND, self.s.forwards, place=self.taken[1]).__aenter__()
            # both may come from one image, and the bot's list tells PCs apart by this number
            await self.m2.run("rm -f /etc/machine-id && systemd-machine-id-setup")
        if with_app:
            if self.fresh:
                await self.m.install_tree()
            await settle(self.m, self.s)
            self.d = await phone(self.m, self.s)

    async def drop(self) -> None:
        d, m, m2, s = self.d, self.m, self.m2, self.s
        self.d = self.m = self.m2 = self.s = None
        for part in (d, m2, m, s):
            if part is not None:
                await part.__aexit__(None, None, None)
        for place in self.taken:
            place.release()
        self.taken = []
