"""What the cases of root_run.py run in: a vpc-root of their own, with its folders in /var/tmp, and the settings of the
installed one where there is one."""
import asyncio
import os
from pathlib import Path

from vpc.root import config as settings
from vpc.root.context import Core
from vpc.tests.real import book


class NotHere(Exception):
    """This PC cannot do the case, or must not."""


def installed():
    """The settings of the installed vpc-root."""
    if not Path("/opt/vpc/vpc/root/undo.py").exists() or not Path(settings.CONFIG).exists():
        raise NotHere("Docketrun Assist is not installed here")
    return settings.load()


class Bench:
    def __init__(self, folder: Path):
        owner = int(os.environ.get("SUDO_UID") or 1000)
        try:
            made = installed()                  # this PC's name, and whether colleagues use it
        except NotHere:                         # a PC that no list names counts as one that colleagues use
            made = settings.Config({"pc": "this PC", "host": "localhost", "shared": True, "uid": owner,
                                    "user": str(owner), "owner_ids": [1], "bot_ids": [1],
                                    "origins": ["https://localhost"]}, folder, False)
        made.state_dir, made.run_dir, made.log_dir = folder / "state", folder / "run", folder / "log"
        made.socket, made.term_socket = str(folder / "root.sock"), str(folder / "term.sock")
        made.token = made.bot_api = made.push_api = ""          # nothing is said to anybody
        made.state_dir.mkdir(mode=0o700)
        self.config, self.folder, self.core = made, folder, Core(made)

    async def verb(self, action: str, **args):
        answer = await self.core.areas.verbs[action](self.core.context(act=action), args, {})
        book.note(action)
        return answer

    async def output(self, *argv: str) -> str:
        return (await self.core.run(list(argv), timeout=60))[1].strip()

    async def job(self, answer: dict) -> None:
        for _ in range(600):
            job = self.core.jobs._all[answer["job"]]
            if job.state != "running":
                assert job.state == "done", job.line
                return
            await asyncio.sleep(0.2)
        raise AssertionError("the job did not end")
