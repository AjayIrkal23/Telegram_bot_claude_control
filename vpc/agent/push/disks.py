"""A disk is nearly full: told once, and again only after it had been free in between."""
EVERY, AGAIN = 300, 86400               # AGAIN: a message that no phone took; every 5 minutes would eat the 20 an hour
GB = 1024**3                            # as the app writes sizes
SMALLEST, LITTLE = 20 * GB, 10 * GB     # smaller file systems do not count; less than this is little on any


class Disks:
    kind = "disk"

    def __init__(self, watch):
        self.watch, self.app = watch, watch.app
        self.later: dict[str, float] = {}       # mount -> not before; in memory: after a restart it is said at once

    async def wait(self) -> None:
        await self.app.clock.sleep(EVERY)

    def forget(self) -> None:
        """What he was told stays told."""

    async def look(self) -> None:
        saved = self.watch.saved
        for disk in (await self.app.topics.read_once("slow"))["disks"]:
            mount, total, told = disk["mount"], disk["total"], saved.get("disks") or []
            # `avail`, not what lies free: ext4 keeps 5 % back for root, and his programs stop when only that is left.
            free, limit = disk.get("avail", total - disk["used"]), max(total * 0.05, LITTLE)
            if total < SMALLEST:
                continue
            if free > limit * 1.5:
                self.later.pop(mount, None)
                if mount in told:
                    saved["disks"] = [one for one in told if one != mount]
            elif mount not in told and free < limit and self.app.clock.mono() >= self.later.get(mount, 0):
                saved["disks"] = [*told, mount]
                text = f"The disk {mount[:200]} is nearly full: {free // GB} GB of {total // GB} free."
                took = await self.watch.tell("disk", text, "overview", f"disk:{mount}")
                if not took:
                    saved["disks"] = told
                    if took is None:
                        self.later[mount] = self.app.clock.mono() + AGAIN
