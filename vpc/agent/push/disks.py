"""A disk is nearly full: told once, and again only after it had been free in between."""
EVERY = 300
GB = 1024**3                            # as the app writes sizes
SMALLEST, LITTLE = 20 * GB, 10 * GB     # smaller file systems do not count; less than this is little on any


class Disks:
    kind = "disk"

    def __init__(self, watch):
        self.watch, self.app = watch, watch.app

    async def wait(self) -> None:
        await self.app.clock.sleep(EVERY)

    def forget(self) -> None:
        """What he was told stays told."""

    async def look(self) -> None:
        saved = self.watch.saved
        for disk in (await self.app.topics.read_once("slow"))["disks"]:
            mount, total, told = disk["mount"], disk["total"], saved.get("disks") or []
            free, limit = total - disk["used"], max(total * 0.05, LITTLE)
            if total < SMALLEST:
                continue
            if mount in told and free > limit * 1.5:
                saved["disks"] = [one for one in told if one != mount]
            elif mount not in told and free < limit:
                saved["disks"] = [*told, mount]
                text = f"The disk {mount[:200]} is nearly full: {free // GB} GB of {total // GB} free."
                if not await self.watch.tell("disk", text, "overview", f"disk:{mount}"):
                    saved["disks"] = told
