"""A job that ran for a minute or longer has ended. One that he cancelled is no news."""
from ...common import mask

EVERY, LONG, MOST = 10, 60, 100


class Jobs:
    kind = "job"

    def __init__(self, watch):
        self.watch, self.app = watch, watch.app

    async def wait(self) -> None:
        """Every change of a job is looked at when it happens, so that its length is right."""
        await self.app.clock.wait(self.app.jobs.news, EVERY)

    def forget(self) -> None:
        if self.watch.saved.get("jobs"):
            self.watch.saved["jobs"] = []

    async def look(self) -> None:
        """saved["jobs"]: those that were seen running and of whose end nobody was told."""
        saved = self.watch.saved
        for job in self.app.jobs.rows():
            waited = saved.get("jobs") or []
            if job["state"] == "running":
                if job["id"] not in waited:
                    saved["jobs"] = [*waited, job["id"]][-MOST:]
            elif job["id"] in waited:
                saved["jobs"] = [one for one in waited if one != job["id"]]
                if job["state"] == "cancelled" or self.app.clock.now() - job["started"] < LONG:
                    continue
                title, how = mask.command(job["title"])[:200], "failed" if job["state"] == "failed" else "ended"
                if not await self.watch.tell("job", f"{title} has {how}.", "activity", f"job:{job['id']}"):
                    saved["jobs"] = waited
