"""The way back of one change: NetworkManager's checkpoint for the ports it touches, the notes in pending-<id>.json and
the root timer that runs undo.py also when vpc-root is gone. guard.py decides when; this only does it."""
import asyncio
import json

from vpc.common.protocol import VpcError

from . import store, undo

BACKSTOP, KEEP_MAX = 30, 20


class WayBack:
    def __init__(self, core):
        self.config, self.run, self.runner = core.config, core.run, core.runner

    async def command(self, argv: list[str]) -> str:
        """Its output; a command that fails raises with its last line."""
        rc, out, err = await self.run(argv, timeout=20)
        if rc != 0:
            said = (err or out).strip().splitlines()
            raise VpcError("failed", said[-1][:200] if said else f"{argv[0]} ended with {rc}")
        return out

    async def quiet(self, argv: list[str]) -> None:
        try:
            await self.run(argv, timeout=20)
        except VpcError:
            pass

    def _path(self, out: str) -> str:
        try:
            path = json.loads(out)["data"][0]
        except (ValueError, KeyError, IndexError, TypeError):
            path = "/recorded" if self.config.record else ""
        if not isinstance(path, str) or not path.startswith("/"):
            raise VpcError("failed", "NetworkManager gave no way back, so nothing was changed.")
        return path

    async def _checkpoint(self, devices, seconds: float, new_profiles: bool) -> str:
        """For just these ports; "" when the change touches none. flag 2: a rollback also deletes the profiles that
        were made since."""
        paths = [self._path(await self.command(["busctl", "--json=short", "call", *undo.NM, "GetDeviceByIpIface",
                                                "s", name])) for name in devices]
        if not paths:
            return ""
        return self._path(await self.command(
            ["busctl", "--json=short", "call", *undo.NM, "CheckpointCreate", "aouu", str(len(paths)), *paths,
             str(round(seconds)), "2" if new_profiles else "0"]))

    def _note(self, change):
        return undo.pending(self.config.state_dir, change.id)

    def _timer(self, change) -> str:
        return f"vpc-undo-{change.id}"

    async def arm(self, change, devices, new_profiles: bool) -> None:
        """All of it or nothing: when a step fails, the ones before are taken away again and the error goes on."""
        try:
            change.point = await self._checkpoint(devices, change.seconds + BACKSTOP, new_profiles)
            store.write(self._note(change), json.dumps(
                {"id": change.id, "kind": change.kind, "what": change.what, "state": "armed", "boot": undo.boot(),
                 "checkpoint": change.point, "undo": change.undo, "msg": ""}).encode())
            await self.command(["systemd-run", f"--unit={self._timer(change)}", f"--on-active={round(change.seconds)}",
                                "--timer-property=AccuracySec=1s", "/usr/bin/python3", "-I",
                                "/opt/vpc/vpc/root/undo.py", change.id])
            await self.outdate(undo.everything(change.undo) | {f"port:{name}" for name in devices})
        except BaseException:
            undo.drop(self._note(change))
            if change.point:
                await self.quiet(["busctl", "call", *undo.NM, "CheckpointDestroy", "o", change.point])
            raise

    async def outdate(self, newer: set[str]) -> None:
        """He changes these things now. An older way back that failed waits for the next start, and must not go over
        that then."""
        def work() -> None:
            with undo.lock(self.config.state_dir):
                for path in self.config.state_dir.glob("pending-*.json"):
                    undo.outdate(path, newer)
        await asyncio.get_running_loop().run_in_executor(None, work)

    def went_back(self, change) -> bool:
        """Whether the timer's undo.py has done its work."""
        try:
            data = store.read(self._note(change))
        except store.Broken:
            return False
        return not data or data["state"] != "armed"

    async def back(self, change) -> str:
        """Undoes it, unless that has happened already. Returns what went wrong."""
        def work() -> dict | None:
            with undo.lock(self.config.state_dir):
                return undo.perform(self._note(change), self.runner)
        found = await asyncio.get_running_loop().run_in_executor(None, work)
        await self.quiet(["systemctl", "stop", f"{self._timer(change)}.timer"])
        if not undo.stays(found):
            undo.drop(self._note(change))
        return found["msg"] if found and found["state"] == "failed" else ""

    async def keep(self, change) -> bool:
        """Makes it last. False when it has gone back before. When a step fails, the way back stays armed."""
        loop = asyncio.get_running_loop()

        def work() -> bool:
            with undo.lock(self.config.state_dir):      # undo.py waits for it: only one of the two happens
                if self.went_back(change):
                    return False
                if change.keep:
                    asyncio.run_coroutine_threadsafe(asyncio.wait_for(change.keep(), KEEP_MAX), loop).result()
                if change.point:                        # else NetworkManager itself would go back a little later
                    rc, out, err = self.runner(["busctl", "call", *undo.NM, "CheckpointDestroy", "o", change.point],
                                               timeout=20)
                    if rc != 0:
                        raise VpcError("failed", "NetworkManager did not let it stay. It goes back by itself.")
                undo.drop(self._note(change))
                return True
        kept = await loop.run_in_executor(None, work)
        await self.quiet(["systemctl", "stop", f"{self._timer(change)}.timer"])
        return kept

    def recover(self) -> list[dict]:
        """At the start: whatever was not kept goes back now, and then what could not go back earlier is tried once
        more. Blocks. Returns what it found."""
        def older(path) -> bool:
            try:
                return (store.read(path) or {}).get("state") == "failed"
            except store.Broken:
                return False
        found = []
        for again, path in sorted((older(path), path) for path in self.config.state_dir.glob("pending-*.json")):
            with undo.lock(self.config.state_dir):
                data = undo.perform(path, self.runner, again=True)
                if again or not undo.stays(data):
                    undo.drop(path)
            if data:
                found.append(data)
            try:
                self.runner(["systemctl", "stop", f"vpc-undo-{path.stem.removeprefix('pending-')}.timer"], timeout=20)
            except VpcError:
                pass
        return found
