"""The rows of power and of who is logged in (contracts 10.3, 11 `count`): what logind, Mutter and QEMU say is the proof."""
import asyncio

from vpc.tests.machines.case import Case, keep, says, sh, until
from vpc.tests.machines.cases.overview import SERVER, act, change_state, rows, told, topic
from vpc.tests.machines.cases.packages import never
from vpc.tests.machines.machine import USER

_SESSION = "loginctl show-user tester -p Display --value"
_LOCKED = "loginctl show-session $(loginctl show-user tester -p Display --value) -p LockedHint --value"
_SAVE = ("busctl --user get-property org.gnome.Mutter.DisplayConfig /org/gnome/Mutter/DisplayConfig "
         "org.gnome.Mutter.DisplayConfig PowerSaveMode")
_PROFILE = "busctl get-property net.hadess.PowerProfiles /net/hadess/PowerProfiles net.hadess.PowerProfiles ActiveProfile"
_PLANNED = "test -e /run/systemd/shutdown/scheduled && cat /run/systemd/shutdown/scheduled || echo nothing planned"
_BOOT = "cat /proc/sys/kernel/random/boot_id"


def desk(action: str, first: str, ask: str, becomes: str, back: str, args: dict | None = None, user: str = "root",
         **more) -> Case:
    """One press on the desktop: `first` sets the state it starts from."""
    async def do(world):
        if first:
            await sh(world.m, first, user)
        before = (await sh(world.m, ask, user)).strip()
        return before, await act(world, action, args)

    async def proof(world, found):
        said = await told(world.m, ask, becomes, user)
        keep(world, "proof.json", {"before": found[0], "answer": found[1], "after": said})

    async def undo(world):
        await sh(world.m, back, user)
    return Case(do, proof, undo, dict(SERVER), **more)


async def _impact(world):
    return await act(world, "power.impact")


async def _impact_proof(world, found):
    said = await sh(world.m, "loginctl list-sessions --no-legend")
    keep(world, "proof.json", {"the app": found, "loginctl": said})
    assert found["running"] == [] and {one["user"] for one in found["users"]} >= {USER}
    for one in found["users"]:
        says(said, rf"\b{one['user']}\b")


async def _logout(world):
    before = (await sh(world.m, _SESSION)).strip()
    assert before, "nobody is logged in at the desktop"
    await act(world, "power.logout")
    return before


async def _logout_proof(world, before):
    said = await told(world.m, f"loginctl show-session {before} -p State --value 2>&1 || echo gone",
                      "closing|gone|No session", seconds=90)
    keep(world, "proof.json", {"session": before, "now": said})


async def _planned(world):
    answer = await act(world, "power.reboot", {"delay_min": 5})
    await change_state(world, answer["change"]["id"], ("pending",))
    return answer, await told(world.m, _PLANNED, "MODE=reboot")


async def _cancel(world):
    _, planned = await _planned(world)
    await act(world, "power.cancel")
    return planned


async def _cancel_proof(world, planned):
    said = await told(world.m, _PLANNED, "nothing planned")
    keep(world, "proof.json", {"planned": planned, "after Stop": said})


async def _reboot(world):
    before = (await sh(world.m, _BOOT)).strip()
    answer = await act(world, "power.reboot", {"delay_min": 0})
    await change_state(world, answer["change"]["id"], ("pending",))
    return before, answer


async def _reboot_proof(world, found):
    before, answer = found

    async def booted():
        try:
            rc, out, _ = await world.m.run(_BOOT, timeout=20)
        except Exception:                                   # it is on its way down or up
            return None
        return out.strip() if rc == 0 and out.strip() and out.strip() != before else None
    after = await until("the PC starts again", booted, 240, 3)
    keep(world, "proof.json", {"boot before": before, "answer": answer, "boot after": after})


async def _off(world):
    answer = await act(world, "power.off", {"delay_min": 0})
    await change_state(world, answer["change"]["id"], ("pending",))
    return answer


async def _off_proof(world, answer):
    code = await asyncio.wait_for(world.m.process.wait(), 180)     # the machine that switches off ends QEMU
    keep(world, "proof.json", {"answer": answer, "QEMU ended with": code})
    assert code == 0


async def _sessions(world):
    async def look():
        found = await topic(world, "sessions")
        return found if any(row["idle_s"] is not None for row in found["rows"]) else None
    return await until("the desktop says since when it is idle", look, 60, 2)


async def _sessions_proof(world, found):
    sid = (await sh(world.m, _SESSION)).strip()
    said = await sh(world.m, f"loginctl show-session {sid} -p Name -p Type -p LockedHint")
    mine = next(row for row in await rows(world, "sessions") if row["id"] == sid)
    keep(world, "proof.json", {"the app": found, "loginctl": said})
    says(said, rf"Name={mine['user']}")
    says(said, rf"Type={mine['type']}")
    says(said, rf"LockedHint={'yes' if mine['locked'] else 'no'}")


CASES = {
    "power.lock": desk("power.lock", "", _LOCKED, "^yes",
                       "loginctl unlock-session $(loginctl show-user tester -p Display --value)"),
    "power.unlock": desk("power.unlock", "loginctl lock-session $(loginctl show-user tester -p Display --value); sleep 3",
                         _LOCKED, "^no", "loginctl unlock-session $(loginctl show-user tester -p Display --value)"),
    "power.screen_off": desk("power.screen_off", "", _SAVE, "^i 3", f"{_SAVE.replace('get-property', 'set-property')} i 0",
                             user=USER),
    "power.screen_on": desk("power.screen_on", f"{_SAVE.replace('get-property', 'set-property')} i 3", _SAVE, "^i 0",
                            f"{_SAVE.replace('get-property', 'set-property')} i 0", user=USER),
    "power.profile": desk("power.profile", "powerprofilesctl set balanced", _PROFILE, '"power-saver"',
                          "powerprofilesctl set balanced", {"name": "power-saver"}),
    "power.impact": Case(_impact, _impact_proof),
    "power.logout": Case(_logout, _logout_proof, not_here=dict(SERVER), breaks=True),
    "power.cancel": Case(_cancel, _cancel_proof),
    "power.reboot": Case(_reboot, _reboot_proof, breaks=True),
    "power.off": Case(_off, _off_proof, breaks=True),
    "power.wake": never("a test machine cannot switch on a computer that is off"),
    "topic.sessions": Case(_sessions, _sessions_proof),
}
