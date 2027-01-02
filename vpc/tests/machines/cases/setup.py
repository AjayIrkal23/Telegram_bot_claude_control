"""The ways through the program (adding-a-pc.md 3), each on a machine of its own. `setup.text` stands in setup_text.py;
`setup.page` goes through the pages as he does (pageflow.py). What happens to a PC that is set up stands in
setup_changes.py, `setup.change.join` needs two machines and stands in join.py, the whole way of the PC with the old
bot (`setup.girni_*`) in girni.py."""
import re

from vpc.install import verify
from vpc.tests.machines import flows, girni, oldpc, pageflow
from vpc.tests.machines.case import Case, alone, keep, says, sh
from vpc.tests.machines.flows import HOME, answers, differ, setup, state, works
from vpc.tests.machines.machine import USER
from vpc.tests.machines.oldpc import OLD, UNIT

SHARED = {"who": "own", "view_first": True, "notice": True, "updates": "list_only"}
# the lines of the end page of a new PC with a desktop, a bot of its own and no other PC (adding-a-pc.md 3.9)
TRIED = ("bot", "root", "agent", "front", "cert", "page", "screen")
# the new bot dies, the old one does not: only ours works in /opt/vpc. It dies after its start is done: killed during
# it, `systemctl restart` itself fails now and then, and the sign of life that the row is about is never looked at
SABOTAGE = ("mkdir -p /etc/systemd/system/claude-rc-bot.service.d\n"
            "cat > /etc/systemd/system/claude-rc-bot.service.d/zz-test.conf <<'E'\n"
            "[Service]\nExecStartPost=+/bin/sh -c 'if [ \"$$(pwd)\" = /opt/vpc ]; then "
            "systemd-run -q --no-block /bin/sh -c \"sleep 0.5; kill -9 $MAINPID\"; fi'\nE\n"
            "systemctl daemon-reload")


async def watched(world) -> None:
    """The secrets of the test into the machine, and every command line of it written down from here on."""
    who, secrets = world.s.who, flows.scratch() / "secrets"
    secrets.write_text(f"{who['token']}\n{who['pin']}\n{who['join']}\n")
    await world.m.put(secrets, "/root/secrets")
    await sh(world.m, "systemd-run -q --unit=vpc-test-ps /bin/sh -c 'while :; do ps -eo args >> /root/ps.txt; "
                      "sleep 0.2; done'")


async def with_address(world):
    await flows.opened(world)
    await watched(world)
    await setup(world, given=answers(world))
    await sh(world.m, "systemctl stop vpc-test-ps")


async def no_secret_shows(world, _):
    keep(world, "lines.json", await works(world))
    found = await sh(world.m, "cat /root/ps.txt /var/lib/vpc-setup/setup.log > /root/seen; journalctl -b --no-pager "
                              ">> /root/seen; systemctl show vpc-setup >> /root/seen; wc -l < /root/seen; "
                              "grep -c -F -f /root/secrets /root/seen || true")
    keep(world, "seen.txt", found)
    says(found, r"\A *\d{3,}\n0\n")


async def by_page(world):
    """From the first question to the end page with the keyboard alone, then the program opened again."""
    await flows.opened(world)
    await watched(world)
    page = pageflow.Page(world)
    try:
        await page.start("vpc-test-setup-page")
        asked, end = await pageflow.new_pc(page)
        menu = await pageflow.reopened(page)
    finally:
        page.list_pictures()
    await sh(world.m, "systemctl stop vpc-test-ps")
    return asked, end, menu


async def by_hand(world, got):
    asked, end, menu = got
    keep(world, "page.json", {"asked": asked, "end page": end, "menu": menu})
    assert tuple(asked) == pageflow.ASKED, f"the page asked {asked}"
    assert "does not work" not in end["text"], f"a line of the end page fails: {end['text'][:800]}"
    for said in (verify.SAYS[one] for one in TRIED):
        assert re.search(rf"{re.escape(said)} *, works\b", end["text"]), f"'{said}' is not there as working: {end['text'][:800]}"
    assert re.search(r"On your phone: open @\S+, tap Assist, then Scan QR\.", end["text"]), end["text"][:800]
    for row in ("Check everything", "Remove"):
        assert any(one.startswith(row) for one in menu["buttons"]), f"the menu has no {row}: {menu['buttons']}"
    await no_secret_shows(world, None)


async def with_script(world):
    await flows.opened(world, by_apt=False)
    await setup(world, run=f"SUDO_ASKPASS={HOME}/.vpc-askpass sh {HOME}/Downloads/install.sh",
                given=answers(world, shared=SHARED))


async def by_script(world, _):
    await works(world)
    found = await sh(world.m, f"cat /etc/vpc/setup.json; ls {HOME}/.cache/docketrun-assist; "
                              "dpkg-query -W -f='${Status}' docketrun-assist 2>/dev/null || echo not-registered")
    keep(world, "script.txt", found)
    says(found, r"\"by\": *\"script\"[\s\S]*\d{4}\.\d\d\.\d\d[\s\S]*not-registered")


async def shared_pc(world):
    await sh(world.m, "systemd-run -q --unit=other-signed-in -p User=other -p PAMName=login /bin/sleep infinity")
    await flows.opened(world)
    await setup(world, given=answers(world, shared=SHARED))
    await sh(world.m, "systemd-run --user -q --unit=vpc-test-window -E DISPLAY=:0 /usr/bin/python3 -I -B "
                      f"{flows.PROGRAM}/install/main.py", user=USER)


async def others_get_nothing(world, _):
    port = (await sh(world.m, f"pid=$(systemctl --user -M {USER}@ show -p MainPID --value vpc-test-window); "
                              "for i in $(seq 30); do ss -tlnpH | grep \"pid=$pid,\" | grep -oE '127.0.0.1:[0-9]+' "
                              "| head -1 | grep . && exit 0; sleep 1; done; exit 1", timeout=60)).strip()
    own = await sh(world.m, f"curl -s -o /dev/null -w 'own=%{{http_code}}' http://{port}/; echo", user=USER)
    other = await sh(world.m, f"echo \"curl -s -o /dev/null -w 'other=%{{http_code}}' http://{port}/ || true\" "
                              "| runuser -u other -- sh; echo")
    await flows.started(world, {"name": "studio-two"}, "--change", "name")    # the socket lasts as long as a run
    socket = await sh(world.m, "for i in $(seq 300); do test -S /run/vpc-setup/sock && break; sleep 0.1; done; "
                               "test -S /run/vpc-setup/sock && echo there; runuser -u other -- python3 -c 'import "
                               "socket; socket.socket(socket.AF_UNIX).connect(\"/run/vpc-setup/sock\")' 2>&1 "
                               "| tail -1")
    keep(world, "other.txt", own + other + socket)
    says(own, r"own=200\b")                             # else the look at the other one says nothing
    says(other, r"other=(000|403)\b")                   # install/web.py: another user gets nothing
    says(socket, r"there\nPermissionError")


async def take_over(world, sabotage: bool = False):
    await oldpc.like_this_pc(world)
    await flows.opened(world)
    before = (await state(world.m), await oldpc.old_files(world.m), await oldpc.others(world.m))
    if sabotage:
        await sh(world.m, SABOTAGE)
    return before, await setup(world, given=answers(world))


async def untouched(world, old: tuple, others: str) -> None:
    folder, unit = await oldpc.old_files(world.m)
    assert folder == old[0], "the folder of the old bot was changed"
    assert unit == old[1], "the unit of the old bot is not as it was"
    assert await oldpc.others(world.m) == others, "something that is none of ours changed"


async def old_bot_comes_back(world, got):
    (files, old, others), _ = got
    await works(world)
    says(await sh(world.m, f"cat {UNIT}"), r"(?m)^WorkingDirectory=/opt/vpc$")
    await setup(world, "--remove")
    await oldpc.alive_old(world)
    left = differ(files, await state(world.m))
    keep(world, "after.txt", "\n".join(left) or "as before")
    assert not left, f"not as before: {left[:8]}"
    await untouched(world, old, others)


async def new_bot_fails(world):
    return await take_over(world, sabotage=True)


async def old_bot_again(world, got):
    (_, old, others), said = got
    keep(world, "said.txt", said)
    says(said, "Your old bot runs again")
    await oldpc.alive_old(world)
    await untouched(world, old, others)


async def bot_back(world):
    got = await take_over(world)
    return got, await flows.typed(world, "sudo vpc setup --bot-back")      # in a terminal: only there is a last page


async def only_old_bot(world, got):
    ((_, old, others), _), said = got
    await oldpc.alive_old(world)
    keep(world, "app.txt", await oldpc.app_stays(world.m))
    await untouched(world, old, others)
    oldpc.says_old_bot(said, world.s.who["pc"])


async def bot_alone(world):
    await flows.opened(world)
    ports = await sh(world.m, "ss -tlnH | awk '{print $4}' | sort")
    await setup(world, given=answers(world, app=False))
    return ports


async def nothing_but_the_bot(world, ports):
    await works(world, app=False)
    found = await sh(world.m, "systemctl cat vpc-root >/dev/null 2>&1 || echo no-root; pgrep -x vpc-door || "
                              "echo no-door; cat /etc/vpc/setup.json")
    keep(world, "alone.txt", found)
    says(found, r"\Ano-root\nno-door\n[\s\S]*\"form\": *\"bot\"")
    assert await sh(world.m, "ss -tlnH | awk '{print $4}' | sort") == ports, "a port was opened"


CASES: dict[str, Case] = {
    "setup.page": alone(by_page, by_hand, limit=2400,
                        not_here={"server": "a server has no desktop and no browser: its setup is setup.text"}),
    "setup.deb": alone(with_address, no_secret_shows), "setup.sh": alone(with_script, by_script),
    "setup.shared": alone(shared_pc, others_get_nothing), "setup.old_bot": alone(take_over, old_bot_comes_back),
    "setup.bot_fails": alone(new_bot_fails, old_bot_again), "setup.bot_back": alone(bot_back, only_old_bot),
    "setup.bot_only": alone(bot_alone, nothing_but_the_bot),
    "setup.girni_way": alone(girni.way, girni.judged, limit=2400, not_here=girni.NOT_HERE),
    "setup.girni_cut_on": alone(girni.cut_on, girni.judged, limit=1800, not_here=girni.NOT_HERE),
    "setup.girni_cut_back": alone(girni.cut_back, girni.judged, limit=1800, not_here=girni.NOT_HERE),
}
