"""The whole way of the PC that gets the app first (oldpc.py), as rows that can be run again: the old bot goes on through
--staging, the chat changes hands at --golive and back and forth, and at the end the PC is as before. After each step
somebody answers exactly once, what is none of ours runs on untouched, no message is lost and no alarm says that the code
changed. A failed check is written down and the way goes on, so that one fault does not hide the steps after it."""
import asyncio
import contextlib
import re

from vpc.tests.machines import flows, oldpc
from vpc.tests.machines.case import keep, pause, sh, until
from vpc.tests.machines.flows import HOME, answers, setup, typed
from vpc.tests.machines.girni_page import NAME, PASSWORD, page_setup, web_sign_in
from vpc.tests.machines.machine import USER
from vpc.tests.machines.oldpc import OLD, OURS

SAME = {"who": "same", "view_first": True, "notice": True, "updates": "list_only"}     # others use his login
ALARM = r"The code of Docketrun Assist on .* changed"
# as the PC that gets it first is; table.py gives a row every column
NOT_HERE = dict.fromkeys(("server", "wayland"), "it is the way of the PC that gets the app first: 22.04 with X11")


def handled(told, ident: int) -> int:
    """How often the message with this id was taken away: a bot that takes a command removes it."""
    return sum(1 for _, method, args in told.asked
               if method == "deletemessage" and str(args.get("message_id")) == str(ident)
               or method == "deletemessages" and str(ident) in re.findall(r"\d+", str(args.get("message_ids"))))


class Probes:
    """A /start every `every` seconds while a step runs: what comes while nobody listens is taken once, later."""

    def __init__(self, world, every: float = 5.0):
        self.world, self.every, self.idents, self.task = world, every, [], None

    @property
    def sent(self) -> int:
        return len(self.idents)

    async def _send(self):
        told = self.world.s.telegram
        while True:
            told.say("/start", self.world.s.who["owner"])
            self.idents.append(told.message)
            await asyncio.sleep(self.every)

    async def __aenter__(self) -> "Probes":
        self.task = asyncio.create_task(self._send())
        return self

    async def __aexit__(self, *_) -> None:
        self.task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self.task

    async def wrong(self) -> list[str]:
        told = self.world.s.telegram

        async def all_taken():
            return all(handled(told, ident) for ident in self.idents)
        with contextlib.suppress(AssertionError):           # the count below says which
            await until("every message is taken", all_taken, 90, 1)
        await pause(5)                                      # for a second one that takes it too
        return [f"message {number} was taken {count} times" for number, ident in enumerate(self.idents, 1)
                if (count := handled(told, ident)) != 1]


class Way:
    """The steps of one row, what was wrong after each, and what is none of ours as it runs."""

    def __init__(self, world):
        self.world, self.steps, self.wrong, self.others = world, [], [], ""
        self.before, self.old = {}, ("", "")        # flows.state and oldpc.old_files before the first setup

    def note(self, step: str, what) -> None:
        self.wrong.append(f"{step}: {what}")
        print(f"girni: {step}: {str(what)[:300]}", flush=True)

    async def begin(self, by_apt: bool) -> None:
        await oldpc.like_this_pc(self.world)
        await flows.opened(self.world, by_apt=by_apt)
        self.others = await oldpc.others(self.world.m)
        self.before, self.old = await flows.state(self.world.m), await oldpc.old_files(self.world.m)

    @contextlib.asynccontextmanager
    async def step(self, name: str, folder: str | None, restarted: bool = False):
        """`folder`: whose bot answers after it; None: either, but one. `restarted`: the PC was off inside it."""
        told = self.world.s.telegram
        since, row = len(told.asked), {"step": name}
        async with Probes(self.world) as probes:
            yield
        for one in await probes.wrong():
            self.note(name, one)
        try:
            row["answers"] = await oldpc.alive(self.world, folder)
        except AssertionError as error:
            self.note(name, error)
        try:
            now = await oldpc.others(self.world.m)
            if not restarted and now != self.others:
                self.note(name, f"what is none of ours changed:\n{self.others}---\n{now}")
            self.others = now
        except AssertionError as error:
            self.note(name, error)
        try:
            files = await oldpc.old_files(self.world.m)
            if files[0] != self.old[0]:
                self.note(name, "the folder of the old bot was changed")
            if folder == OLD and files[1] != self.old[1]:       # while ours is in place the unit is ours
                self.note(name, "the unit of the old bot is not as it was")
        except AssertionError as error:
            self.note(name, error)
        said = [args.get("text", "") for _, method, args in told.asked[since:]
                if method in ("sendmessage", "editmessagetext")]
        for alarm in [one for one in said if re.search(ALARM, one)][:1]:
            self.note(name, f"an alarm: {alarm[:200]}")
        self.steps.append(row | {"messages": probes.sent, "wrong so far": len(self.wrong)})
        keep(self.world, "steps.json", {"steps": self.steps, "wrong": self.wrong})

    async def same_certificates(self, step: str, before: str) -> str:
        now = await certificates(self.world)
        if now != before:
            self.note(step, f"the certificate files or the ACME account changed:\n{before}---\n{now}")
        return now


async def certificates(world) -> str:
    """The certificate and the ACME account of the PC, once its address answers."""
    await flows.works(world)
    found = await sh(world.m, f"cd {HOME}/.local/state/vpc/certs && find . -type f -exec sha256sum {{}} + | sort -k 2")
    assert "acme_account+key" in found, f"there is no account: {found!r}"
    return found


async def vpc(world, words: str, *rules: tuple, **more) -> str:
    return await typed(world, f"sudo vpc setup {words}".strip(), *rules, **more)


async def golive_again(world) -> None:
    """A second --golive on a public PC with our bot: it runs to its end, or it is refused without a change."""
    said = await vpc(world, "--golive", codes=(0, 2))
    assert re.search(r"is set up\.|Nothing was changed", said), f"--golive again said: {said[-400:]}"


async def colleague_again(world) -> None:
    """After a start of the PC: the colleague signs in again, and his session of claude is there again."""
    await sh(world.m, f"{oldpc.SIGNED_IN}\n{oldpc.SESSION}")

    async def all_run():
        with contextlib.suppress(AssertionError):
            return await oldpc.others(world.m)
    await until("what is none of ours runs again", all_run, 180, 5)


# ---- the rows

async def way(world) -> Way:
    """Through the page with --staging, then every change of hands, an update, a restart and the removal."""
    from vpc.tests.machines.cases.setup_changes import updated
    row = Way(world)
    await row.begin(by_apt=True)
    async with row.step("setup --staging through the page", OLD):
        await page_setup(world)
    async with row.step("sign in on the web", OLD):
        await web_sign_in(world)
    async with row.step("--golive", OURS):
        await vpc(world, "--golive")
    made = await certificates(world)
    async with row.step("--golive again", OURS):
        await golive_again(world)
    made = await row.same_certificates("--golive again", made)
    async with row.step("--bot-back", OLD):
        await vpc(world, "--bot-back")
    try:
        await oldpc.app_stays(world.m)
    except AssertionError as error:
        row.note("--bot-back", error)
    async with row.step("--golive after --bot-back", OURS):
        await vpc(world, "--golive")
    await row.same_certificates("--golive after --bot-back", made)
    async with row.step("an update to a newer build", OURS):
        await updated(world)
    async with row.step("a restart", OURS, restarted=True):
        await world.m.shutdown()
        await world.m.start()
        await colleague_again(world)
    async with row.step("--remove", OLD):
        await vpc(world, "--remove")
    if left := flows.differ(row.before, await flows.state(world.m)):
        row.note("--remove", f"not as before: {left[:8]}")
    return row


async def golive_in_background(world) -> None:
    """`--golive` that goes on by itself: a power cut takes no terminal down with it."""
    line = f"SUDO_ASKPASS={HOME}/.vpc-askpass sudo -A vpc setup --golive --answers /root/golive.json"
    await sh(world.m, "echo '{}' > /root/golive.json; chmod 600 /root/golive.json; sync\n"
                      f"runuser -u {USER} -- env HOME={HOME} setsid sh -c '{line} > {HOME}/golive.log 2>&1' "
                      ">/dev/null 2>&1 &")


async def cut(world, pick: str) -> Way:
    """The power goes in the middle of --golive, between the old bot's stop and the start of ours. `pick`: the number
    of [Go on] (1) or [Put everything back] (2) at the next start of the program."""
    from vpc.tests.machines.cases.disasters_killed import cut_at
    row = Way(world)
    await row.begin(by_apt=False)
    async with row.step("setup --staging with install.sh", OLD):
        given = answers(world, shared=SAME, login={"how": "new", "user": NAME, "password": PASSWORD})
        await setup(world, "--staging", given=given,
                    run=f"SUDO_ASKPASS={HOME}/.vpc-askpass sh {HOME}/Downloads/install.sh")
    async with row.step("the power is cut in --golive", None, restarted=True):
        struck = await cut_at(world, "Starting the bot", lambda: golive_in_background(world))
        keep(world, "cut.json", struck)
        await colleague_again(world)
    back = pick == "2"
    async with row.step("[Put everything back]" if back else "[Go on]", OLD if back else OURS):
        said = await vpc(world, "", (r"Choose a number \[1\]: $", pick), codes=(3 if back else 0,))
        assert "was broken off" in said, f"there was nothing broken off: {said[-400:]}"
    if back:
        async with row.step("--golive", OURS):
            await vpc(world, "--golive")
    made = await certificates(world)
    async with row.step("--golive again", OURS):
        await golive_again(world)
    await row.same_certificates("--golive again", made)
    return row


async def cut_on(world) -> Way:
    return await cut(world, "1")


async def cut_back(world) -> Way:
    return await cut(world, "2")


async def judged(world, row: Way) -> None:
    keep(world, "steps.json", {"steps": row.steps, "wrong": row.wrong})
    assert row.steps, "no step was done"
    assert not row.wrong, f"{len(row.wrong)} wrong, the first: {row.wrong[0][:250]}"
