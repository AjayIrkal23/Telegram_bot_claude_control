"""One QEMU machine on top of an image (contracts 30.6): `async with Machine(column) as m`.

    python vpc/tests/machines/machine.py <column> [--fresh] [--no-app] [-- command]

makes the snapshot with the working copy installed when there is none for this state of the tree, starts a machine
from it and runs the command in it as root. The machine dies with this program."""
import argparse
import asyncio
import contextlib
import json
import os
import shutil
import signal
import sys
import time
from pathlib import Path

if __package__ in (None, ""):               # started as a file: import from the folder that holds vpc/
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from vpc.tests.machines import places, qemu  # noqa: E402
from vpc.tests.machines.places import HOME  # noqa: E402
from vpc.tests.machines.remote import Remote, free_port  # noqa: E402

DATA = Path(__file__).resolve().parent / "images"
USER = "tester"


def column_data(column: str) -> dict:
    path = DATA / f"{column}.json"
    if not path.is_file():
        raise RuntimeError(f"no image is described for '{column}' (images/*.json)")
    return json.loads(path.read_text())


def image(column: str, name: str = "ready") -> Path:
    return HOME / "images" / column / f"{name}.qcow2"


def sweep(folder: Path = HOME / "run") -> None:
    """The folders of runs whose program was killed before it could remove them."""
    for left in folder.glob("*-*"):
        if not Path(f"/proc/{left.name.split('-')[0]}").exists():
            shutil.rmtree(left, ignore_errors=True)


class Machine(Remote):
    def __init__(self, column: str, forwards: dict[str, int] | None = None, base: Path | None = None, place=None,
                 internet: bool = False, extra: tuple = (), size: str | None = None, desktop: bool | None = None):
        self.column, self.data = column, column_data(column)
        self.forwards = dict(forwards or {})
        self.addresses = {name: f"10.0.2.{100 + i}" for i, name in enumerate(self.forwards)}
        self.base, self.place, self.internet, self.extra, self.size = base, place, internet, extra, size
        self.desktop = self.data["desktop"] if desktop is None else desktop
        self.dir = HOME / "run" / f"{os.getpid()}-{os.urandom(3).hex()}"
        self.disk = self.dir / "disk.qcow2"
        self.process = self.channel = self.watch = None
        self.starved, self.own_place, self.port = False, place is None, 0

    async def __aenter__(self) -> "Machine":
        base = self.base or image(self.column)
        if not base.is_file():
            raise RuntimeError(f"no image {base}: python vpc/tests/machines/image.py rebuild {self.column}")
        self.place = self.place or (await places.Places().take(1))[0]
        try:
            sweep()
            self.dir.mkdir(parents=True, mode=0o700)
            (self.dir / "base").write_text(str(base))           # tree.forget takes away no disk that one stands on
            await qemu.overlay(base, self.disk, self.size)
            await self.start()
        except BaseException:
            await self.__aexit__()
            raise
        return self

    async def __aexit__(self, *_) -> None:
        await self._stop()
        shutil.rmtree(self.dir, ignore_errors=True)
        if self.place and self.own_place:
            self.place.release()
            self.place = None

    async def start(self) -> None:
        """Also after cut_power: the same disk, as it was left."""
        self.port = free_port()
        forwards = [(self.addresses[name], port) for name, port in self.forwards.items()]
        command = qemu.argv(self.dir, self.disk, self.data, self.port, forwards, self.internet, self.extra)
        with open(self.dir / "qemu.log", "ab") as log:
            self.process = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.DEVNULL,
                                                                stdout=log, stderr=log)
        self.watch = asyncio.create_task(self._watch())
        await self.wait("true", 300, "ssh")
        if self.desktop:
            await self.wait(f"pgrep -u {USER} -x gnome-shell >/dev/null", 240, "the desktop")
        if self.forwards:
            lines = "".join(f"{address} {name} # vpc-test\n" for name, address in self.addresses.items())
            rc, _, error = await self.run(f"sed -i '/# vpc-test$/d' /etc/hosts && cat >>/etc/hosts <<'E'\n{lines}E")
            if rc:
                raise RuntimeError(f"/etc/hosts of the machine: {error.strip()}")

    async def wait(self, command: str, seconds: float, what: str) -> None:
        end, last = time.monotonic() + seconds, ""
        while time.monotonic() < end:
            if self.process.returncode is not None:
                raise RuntimeError(f"the machine ended while waiting for {what}:\n{self.log()}")
            rc, _, last = await self._ssh("bash -s", command.encode(), 20)
            if rc == 0:
                return
            await asyncio.sleep(2)
        raise RuntimeError(f"{what} did not come in {seconds:.0f} s ({last.strip()[-200:]})\n{self.log()}")

    def log(self) -> str:
        return "".join(f"--- {name}\n{(self.dir / name).read_text(errors='replace')[-2000:]}\n"
                       for name in ("qemu.log", "serial.log") if (self.dir / name).is_file())

    async def qmp(self, command: str, **args) -> dict:
        if self.channel is None:
            self.channel = await qemu.qmp(self.dir)
        return await self.channel.execute(command, args)

    async def picture(self, monitor: int = 0) -> Path:
        """A PNG in the folder of the run: copy it to the evidence before the machine is gone."""
        ppm = self.dir / f"screen{monitor}.ppm"
        await self.qmp("screendump", filename=str(ppm), device="video", head=monitor)
        return qemu.png(ppm, ppm.with_suffix(".png"))

    async def _stop(self) -> None:
        if self.watch:
            self.watch.cancel()
        if self.channel:
            self.channel.close()
            self.channel = None
        if self.process:
            if self.process.returncode is None:
                self.process.kill()
            await self.process.wait()

    async def cut_power(self) -> None:
        await self.qmp("quit")
        await asyncio.wait_for(self.process.wait(), 30)
        await self._stop()

    async def ends(self, seconds: float = 60) -> None:
        """The machine switches itself off (a power cut struck from inside); `start` brings it back."""
        await asyncio.wait_for(self.process.wait(), seconds)
        await self._stop()

    async def shutdown(self) -> None:
        """A clean end, so that the disk can become a snapshot."""
        # not through run(): the connection may end with the machine, and run() would then ask one that is going
        rc, _, _ = await self._ssh("sync; systemctl --no-block poweroff", b"", 30)
        if rc:
            with contextlib.suppress(OSError, RuntimeError, ValueError):
                await qemu.guest(self.dir, "sync; systemctl --no-block poweroff", 30)
        await asyncio.wait_for(self.process.wait(), 180)
        await self._stop()

    async def _watch(self) -> None:
        """Memory that runs out ends the youngest machine; its case has no result and runs again."""
        while self.process.returncode is None:
            await asyncio.sleep(places.LOOK)
            if places.starved(places.read_figures()) and self.place.youngest():
                print("machines: memory is short, the youngest machine is stopped", file=sys.stderr, flush=True)
                self.starved = True
                self.process.kill()
                return

    async def install_tree(self, app: bool = True) -> None:
        from vpc.tests.machines import tree
        await tree.install(self, app)

    async def install_deb(self, answers: dict) -> None:
        from vpc.tests.machines import tree
        await tree.install_deb(self, answers)


async def command(options, words: list[str]) -> int:
    from vpc.tests.machines import tree
    began = time.monotonic()
    base = None if options.fresh else await tree.snapshot(options.column, not options.no_app)
    ready = time.monotonic()
    async with Machine(options.column, base=base) as m:
        started = time.monotonic()
        if options.fresh:
            await m.install_tree(not options.no_app)
        print(f"machines: snapshot {ready - began:.0f} s, start {started - ready:.0f} s, install "
              f"{time.monotonic() - started:.0f} s", file=sys.stderr, flush=True)
        if not words:
            return 0
        rc, out, error = await m.run(" ".join(words), timeout=600)
        sys.stdout.write(out)
        sys.stderr.write(error)
        return rc


def main(argv: list[str]) -> int:
    split = argv.index("--") if "--" in argv else len(argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("column")
    parser.add_argument("--fresh", action="store_true", help="from the plain image, not from a snapshot")
    parser.add_argument("--no-app", action="store_true", help="the form without an address: the bot alone")
    options = parser.parse_args(argv[:split])
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    return asyncio.run(command(options, argv[split + 1:]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
