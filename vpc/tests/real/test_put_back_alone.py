"""Changes that are taken back and that somebody at this PC or beside it would notice: sound, the quick switches,
Bluetooth, a speed test, a note on the desktop, and at the very end the screens and the lock. All of it only with
VPC_REAL_ALONE=1; on a PC that colleagues use it is skipped."""
import asyncio
import json
import time

import pytest

from vpc.agent.areas.settings_rows import ROWS
from vpc.agent.context import VpcError
from vpc.agent.desktop import gs
from vpc.agent.system import sessions
from vpc.tests.real import book
from vpc.tests.real.hands import alone, do, left_alone, put_back

pytestmark = alone


def sounds(pc) -> dict:
    """The output that is the default now."""
    found = pc.run(pc.areas.topics["sound"].read(pc.ctx, {}))["sinks"]
    default = next((one for one in found if one["default"]), None)
    if default is None:
        pytest.skip("this PC has no sound output")
    return default


def near(got: float, want: float):
    assert abs(got - want) < 0.006, f"{got} instead of {want}"


def test_volume_and_balance_go_one_step_up_and_back(pc):
    was = sounds(pc)
    where = {"kind": "sink", "ref": was["ref"]}
    step = 0.01 if was["volume"] <= 0.98 else -0.01

    def back():
        do(pc, "sound.volume", **where, value=was["volume"])
        near(sounds(pc)["volume"], was["volume"])
    with put_back("the volume", back):
        do(pc, "sound.volume", **where, value=round(was["volume"] + step, 3))
        near(sounds(pc)["volume"], was["volume"] + step)
    if "balance" not in was:
        pytest.skip("this output has no left and right")

    def straight():
        do(pc, "sound.balance", **where, value=was["balance"])
        near(sounds(pc)["balance"], was["balance"])
    with put_back("the balance", straight):
        do(pc, "sound.balance", **where, value=round(was["balance"] - 0.02 if was["balance"] > 0
                                                     else was["balance"] + 0.02, 2))


def test_mute_goes_on_and_off_again(pc):
    was = sounds(pc)
    where = {"kind": "sink", "ref": was["ref"]}

    def back():
        do(pc, "sound.mute", **where, on=was["mute"])
        assert sounds(pc)["mute"] == was["mute"]
    with put_back("mute", back):
        do(pc, "sound.mute", **where, on=not was["mute"])
        assert sounds(pc)["mute"] != was["mute"]


@pytest.mark.parametrize("row_id", ["night.on", "dnd", "weeknumbers"])
def test_a_switch_of_the_settings_goes_over_and_back(pc, row_id):
    """Put back exactly: a key that he never set is reset, not written."""
    row = next(one for one in ROWS if one.id == row_id)
    env = pc.run(pc.ctx.env())

    def key(what: str, **more) -> dict:
        return pc.run(gs.batch(pc.ctx, [gs.op(what, row.keys[0], **more)], env))[0]

    def view() -> dict:
        return next(one for one in do(pc, "settings.list", panel=row.panel) if one["id"] == row_id)
    before = key("read")
    if not (before["ok"] and before["writable"]):
        pytest.skip(f"this PC has no switch {row_id}")
    was = view()["value"]

    def back():
        key("write", value=before["value"]) if before["user"] else key("reset")
        now = key("read")
        assert (now["value"], now["user"]) == (before["value"], before["user"])
    with put_back(f"the switch {row_id}", back):
        do(pc, "settings.set", id=row_id, value=json.dumps(not was))
        assert view()["value"] is not was
    book.note(f"setting.{row_id}")


def test_the_power_mode_that_is_on_is_set_again(pc):
    rc, out, _ = pc.run(pc.ctx.run(["busctl", "--json=short", "get-property", "net.hadess.PowerProfiles",
                                    "/net/hadess/PowerProfiles", "net.hadess.PowerProfiles", "ActiveProfile"]))
    if rc != 0:
        pytest.skip("this PC has no power modes")
    do(pc, "power.profile", name=json.loads(out)["data"])


def bluetooth(pc) -> dict:
    found = pc.run(pc.areas.topics["bt"].read(pc.ctx, {}))
    if not found["present"]:
        pytest.skip("this PC has no Bluetooth")
    return found


def test_a_bluetooth_search_of_five_seconds(pc):
    if not bluetooth(pc)["powered"]:
        pytest.skip("Bluetooth is off")
    with put_back("the search", lambda: do(pc, "bt.scan", on=False)):
        do(pc, "bt.scan", on=True)
        time.sleep(5)


def test_bluetooth_goes_off_and_on_again_when_nothing_is_connected(pc):
    found = bluetooth(pc)
    if not found["powered"] or any(device["connected"] for device in found["devices"]):
        pytest.skip("Bluetooth is off already, or something is connected")

    def powered(want: bool):
        for _ in range(20):
            if bluetooth(pc)["powered"] is want:
                return
            pc.run(asyncio.sleep(0.5))
        raise AssertionError(f"Bluetooth is {'off' if want else 'on'} still")

    def on():
        do(pc, "bt.power", on=True)
        powered(True)
    with put_back("Bluetooth", on):
        do(pc, "bt.power", on=False)
        powered(False)


def test_one_speed_test(pc):
    assert do(pc, "speed.run")


def test_a_note_on_the_desktop(pc):
    do(pc, "notify.send", title="Docketrun Assist", text="A test of the app on this PC. Nothing to do.")


def test_the_screens_go_dark_and_wake(pc):
    left_alone(pc)
    with put_back("the screens", lambda: do(pc, "power.screen_on")):
        do(pc, "power.screen_off")
        time.sleep(3)


def test_the_desktop_locks_and_unlocks(pc):
    """Last of all, and only when nobody has been there for ten minutes: it must not stay locked."""
    left_alone(pc)

    def locked() -> str:
        found = pc.run(sessions.display_session(pc.ctx))
        if not found:
            pytest.skip("nobody is logged in to a desktop at this PC")
        return found[1].get("LockedHint", "")
    if locked() == "yes":
        pytest.skip("the desktop is locked already")

    def unlock():
        try:
            do(pc, "power.unlock")
        except VpcError as error:
            raise AssertionError(error.msg) from None
        pc.run(asyncio.sleep(2))
        assert locked() != "yes", "the desktop is still locked"
    with put_back("the lock", unlock):
        do(pc, "power.lock")
        pc.run(asyncio.sleep(3))
        assert locked() == "yes"
