"""The parts of the installer (`install.*`): one run with an address for them all, then each asked of the system."""
import json

from vpc.tests.machines import flows
from vpc.tests.machines.case import Case, keep, says, sh
from vpc.tests.machines.flows import HOME, answers, differ, setup, state, works
from vpc.tests.machines.machine import USER

CASES: dict[str, Case] = {}
NO_DESKTOP = {"server": "the row belongs to the desktop, and a server has none"}
PASSWORD = "only-for-a-test-machine-1"      # of the web login inside a test machine


async def once(world) -> dict:
    """The run, once for each machine; what was on the PC before it."""
    if "before" not in world.cache:
        await flows.opened(world)
        before = await state(world.m)
        await setup(world, given=answers(world, login={"how": "new", "user": "ajay", "password": PASSWORD}))
        world.cache["before"] = before
    return world.cache["before"]


def part(name: str, command: str, pattern: str, user: str = "root", **more) -> None:
    async def proof(world, _):
        found = await sh(world.m, command, user=user)
        keep(world, "part.txt", found)
        says(found, pattern)
    CASES[f"install.{name}"] = Case(once, proof, needs="deb", **more)


part("packages", "awk '$2==\"installed\"{print $1}' /var/lib/vpc/packages.txt | while read -r one; do "
     "dpkg-query -W -f='${Package} ${Status}\\n' \"$one\"; done", r"\A(\S+ install ok installed\n)+\Z")
part("system", f"loginctl show-user {USER} -p Linger", r"^Linger=yes")
part("files", "grep -o '\"build\": *\"[^\"]*\"' /opt/vpc/release.json; stat -c %U /opt/vpc; "
     "echo writable=$(find /opt/vpc -perm -o+w | wc -l)", r"\"build\".*\nroot\nwritable=0\b")
part("settings", f"stat -c '%a %U' {HOME}/.config/claude-rc-bot/bot.env; python3 -c 'import json; "
     "d=json.load(open(\"/etc/vpc/setup.json\")); print(d[\"form\"], d[\"state\"])'", rf"600 {USER}\napp done")
part("units", "systemctl is-enabled vpc-root claude-rc-bot; systemctl is-active vpc-root claude-rc-bot; "
     f"systemctl --user -M {USER}@ is-active vpc-agent", r"\Aenabled\nenabled\nactive\nactive\nactive\n")
part("join", "vpc status", r"web login: +set")

EXTENSION = "virtual-pc@docketrun"


async def desktop_part(world, _):
    """install.md 1, step 8: the GNOME extension on Wayland alone; on X11 nothing of it may appear."""
    found = await sh(world.m, "gsettings get org.gnome.shell enabled-extensions; test -d "
                     f"{HOME}/.local/share/gnome-shell/extensions/{EXTENSION} && echo there || echo absent", user=USER)
    keep(world, "part.txt", found)
    if world.m.column.endswith("-wayland"):
        says(found, rf"'{EXTENSION}'[^\n]*\nthere\n")
    else:
        assert EXTENSION not in found, f"on X11 the extension is not added: {found[-300:]}"
        says(found, r"\]\nabsent\n")


CASES["install.desktop"] = Case(once, desktop_part, needs="deb", not_here=NO_DESKTOP)


async def bot_part(world, _):
    keep(world, "bot.txt", str(await flows.alive(world.m)))
    assert any("is set up. Tap /start." in one for one in world.s.telegram.texts()), "the chat was not told"


async def verify_part(world, _):
    from vpc.tests.machines.bench import phone
    found = await works(world)          # the setup took a name of its own for this PC
    host = json.loads(await sh(world.m, f"cat {HOME}/.config/vpc/agent.json") or "{}").get("host")
    try:
        device = await phone(world.m, world.s, host=host)
    except RuntimeError:                    # what the PC and the front say, for whoever reads the failure
        said = await sh(world.m, "vpc status; journalctl -b --no-pager -u vpc-root | tail -30; "
                        f"journalctl -b --no-pager _SYSTEMD_USER_UNIT=vpc-agent.service | tail -40")
        front = world.s.out / "front.log"
        keep(world, "no-phone.txt", said + (front.read_text(errors="replace")[-3000:] if front.exists() else ""))
        raise
    await device.__aexit__(None, None, None)
    keep(world, "lines.json", found | {"phone": "paired and unlocked"})


async def remove(world):
    before = await once(world)
    await setup(world, "--remove")
    return before, await state(world.m)


async def removed(world, both):
    left = differ(*both)
    keep(world, "left.txt", "\n".join(left) or "as before")
    assert not left, f"not as before: {left[:8]}"


CASES["install.bot"] = Case(once, bot_part, needs="deb")
CASES["install.verify"] = Case(once, verify_part, needs="deb")
CASES["install.remove"] = Case(remove, removed, needs="deb", breaks=True)
