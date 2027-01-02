"""What happens to a PC that is set up (adding-a-pc.md 4 and 5): an address later, each change, golive, repair, going
on after a cut, an update, the way back and the removal by apt."""
import json
import re

from vpc.tests.machines import flows
from vpc.tests.machines.case import Case, alone, keep, says, sh, until
from vpc.tests.machines.cases.setup import SHARED, bot_alone
from vpc.tests.machines.flows import HOME, answers, apt, setup, works
from vpc.tests.machines.machine import USER

SETUP_JSON = "cat /etc/vpc/setup.json"
BOT_ENV = f"cat {HOME}/.config/claude-rc-bot/bot.env"
TMUX = f"env HOME={HOME} tmux -L claude-rc list-panes -a -F '#{{session_name}} #{{pane_pid}}'"
NEW_SESSION = f"env HOME={HOME} tmux -L claude-rc new-session -d -s rc-demo sleep 9999"


async def is_set_up(world) -> None:
    await flows.opened(world)
    await setup(world, given=answers(world))


async def address(world) -> str:
    return json.loads(await sh(world.m, f"cat {HOME}/.config/vpc/agent.json") or "{}").get("host", "")


async def build(world) -> str:
    return json.loads(await sh(world.m, SETUP_JSON) or "{}").get("build", "")


async def session(world) -> str:
    await sh(world.m, NEW_SESSION, user=USER)
    return await sh(world.m, TMUX, user=USER)


async def same_session(world, pane: str) -> None:
    says(pane, r"rc-demo \d+")
    assert await sh(world.m, TMUX, user=USER) == pane, "the session that ran does not run any more"


async def address_later(world):
    await bot_alone(world)
    pane = await session(world)
    await setup(world, "--change", "address",
                given={"server": world.s.line, "pin": world.s.who["pin"], "login": {"how": "later"}})
    return pane


async def session_lives(world, pane):
    keep(world, "lines.json", await works(world))
    await same_session(world, pane)


def change(kind: str, given, command: str, pattern: str) -> Case:
    async def do(world):
        await is_set_up(world)
        host = await address(world)
        await setup(world, "--change", kind, given=given(world))
        return host

    async def proof(world, host):
        found = await sh(world.m, command)
        keep(world, "changed.txt", found)
        says(found, pattern)
        await works(world)
        now = await address(world)
        assert host and (now != host) == (kind == "address"), f"the address was {host} and is {now}"
    return alone(do, proof)


async def staged(world):
    await flows.opened(world)
    await setup(world, "--staging", given=answers(world))
    quiet = (await world.m.run("systemctl is-active claude-rc-bot"))[1].strip()
    await setup(world, "--golive")
    return quiet


async def public(world, quiet):
    assert quiet in ("inactive", "unknown"), f"after --staging the bot was {quiet!r}"
    keep(world, "lines.json", await works(world))


async def another_python(world):
    await is_set_up(world)
    await sh(world.m, f"sed -i 's/^version *=.*/version = 3.9.0/' {HOME}/.local/share/vpc/venv/pyvenv.cfg")
    await setup(world, "--repair")


async def built_anew(world, _):
    found = await sh(world.m, f"python3 -V; grep '^version' {HOME}/.local/share/vpc/venv/pyvenv.cfg")
    keep(world, "python.txt", found)
    says(found, r"Python (\d+\.\d+)\.\d+\nversion *= *\1\.")
    await works(world)


async def cut_and_resume(world):
    await flows.opened(world)
    await flows.started(world, answers(world))
    await flows.at_step(world, 3)
    await world.m.cut_power()
    await world.m.start()
    broken = await sh(world.m, "cat /var/lib/vpc-setup/state.json")
    await flows.started(world, {"pin": world.s.who["pin"], "login": {"how": "later"}}, "--resume")

    async def done():
        return json.loads(await sh(world.m, "cat /var/lib/vpc-setup/state.json") or "{}").get("state") == "done"
    try:
        await until("the end of the resumed setup", done, 420, 5)
    finally:                                    # what it said, for whoever reads a failure
        keep(world, "resume.txt", await sh(world.m, f"cat {HOME}/setup-run.log; cat /etc/pip.conf; curl -sS -m 10 -o "
                                           "/dev/null -w 'mirror %{http_code}\\n' https://pip.machines.internal/simple/"
                                           f"pip/ 2>&1; runuser -u {USER} -- {HOME}/.local/share/vpc/venv.new/bin/pip "
                                           "install --require-hashes --only-binary :all: --no-input -r /var/lib/"
                                           "vpc-setup/release-*/requirements-app.txt 2>&1 | tail -12; true"))
    return broken


async def went_on(world, broken):
    keep(world, "cut.json", broken)
    says(broken, r"\"state\": *\"(running|broken)\"")
    keep(world, "lines.json", await works(world))


async def updated(world, broken: bool = False, build: str = flows.LATER) -> dict:
    """The later build installed over the one that runs; what the setup noted as its last run."""
    deb = flows.newer(broken, build)
    before = json.loads(await sh(world.m, SETUP_JSON) or "{}").get("last")
    await world.m.put(deb, f"/root/{deb.name}")
    await apt(world.m, f"install /root/{deb.name}")

    async def told():
        found = json.loads(await sh(world.m, SETUP_JSON) or "{}")
        last = found.get("last") or {}
        new = last != before and last.get("kind") == "update"
        return last if new and found.get("state") == "done" else None
    return await until("the update of the package", told, 540, 5)


async def over_the_one_before(world):
    await is_set_up(world)
    pane, first = await session(world), await build(world)
    return pane, first, await updated(world)


async def newer_runs(world, got):
    pane, first, last = got
    keep(world, "last.json", last)
    assert last.get("ok") is True and await build(world) == flows.LATER != first, f"the update ended: {last}"
    await works(world)
    await same_session(world, pane)


async def back_again(world):
    _, first, _ = await over_the_one_before(world)
    await setup(world, "--back", run=f"SUDO_ASKPASS={HOME}/.vpc-askpass /usr/bin/python3 -I -B "
                                     "/opt/vpc/install/main.py")
    return first


async def before_runs(world, first):
    now = await build(world)
    keep(world, "build.txt", f"first {first}, now {now}")
    assert first and now == first, f"back gave {now}, not {first}"
    await works(world)


def by_apt(word: str, kept: bool) -> Case:
    """`apt-get remove` and `purge` (contracts 28.6, the table)."""
    async def do(world):
        await is_set_up(world)
        await apt(world.m, f"{word} docketrun-assist")

    async def proof(world, _):
        found = await sh(world.m, "for one in /opt/vpc /etc/systemd/system/vpc-root.service /etc/systemd/system/"
                                  "claude-rc-bot.service /etc/vpc /var/lib/vpc; do test -e $one && echo \"$one there\""
                                  " || echo \"$one gone\"; done; "
                                  "dpkg-query -W -f='${Status}\\n' docketrun-assist 2>/dev/null || echo purged")
        keep(world, "gone.txt", found)
        says(found, r"/opt/vpc gone\n.*vpc-root.service gone\n.*claude-rc-bot.service gone\n/etc/vpc gone\n")
        says(found, rf"/var/lib/vpc {'there' if kept else 'gone'}\n")
        says(found, r"(deinstall ok config-files|purged)\s*\Z")
    return alone(do, proof)


async def upgraded_under_apt(world):
    await is_set_up(world)
    last = await updated(world)
    return last, await sh(world.m, "journalctl -u vpc-setup-update --no-pager -o cat")


async def ended_well(world, got):
    last, log = got
    keep(world, "update-unit.txt", log)
    assert last.get("ok") is True and log.strip(), f"the unit of the update: {last}"


CASES: dict[str, Case] = {
    "setup.add_address": alone(address_later, session_lives),
    "setup.change.name": change("name", lambda w: {"name": "studio-two"}, f"{BOT_ENV}; {SETUP_JSON}",
                                r"PC_NAME=studio-two[\s\S]*\"name\": *\"studio-two\""),
    "setup.change.address": change("address", lambda w: {"server": w.s.line, "login": {"how": "later"}},
                                   SETUP_JSON, r"\"state\": *\"done\""),
    "setup.change.server": change("server", lambda w: {"server": w.s.line}, SETUP_JSON, r"\"state\": *\"done\""),
    "setup.change.bot": change("bot", lambda w: {"bot": {"token": flows.OTHER_TOKEN}, "owner": w.s.who["owner"]},
                               BOT_ENV, re.escape(f"TELEGRAM_BOT_TOKEN={flows.OTHER_TOKEN}")),
    "setup.change.shared": change("shared", lambda w: {"shared": SHARED}, SETUP_JSON, r"\"who\": *\"own\""),
    "setup.golive": alone(staged, public), "setup.repair": alone(another_python, built_anew),
    "setup.resume": alone(cut_and_resume, went_on), "setup.update": alone(over_the_one_before, newer_runs),
    "setup.back": alone(back_again, before_runs), "setup.apt_remove": by_apt("remove", kept=True),
    "setup.apt_purge": by_apt("purge", kept=False), "setup.apt_upgrade": alone(upgraded_under_apt, ended_well),
}
