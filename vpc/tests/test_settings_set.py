"""`settings.set` and `.reset`: only a row of the list and a value of its kind are taken, what the PC does not keep is
said, and every call reads the PC again."""
import asyncio

import pytest
from data.desktop.listing import gnome_has, listed, machine, one, run, set_  # noqa: F401  (machine is a fixture)

from vpc.agent.areas import settings
from vpc.agent.context import VpcError
from vpc.agent.desktop import read, read_system, write


@pytest.mark.parametrize("systemd", [True, False])
def test_a_button_for_temporary_files_stands_only_where_gnome_deletes_them(machine, monkeypatch, tmp_path, systemd):  # noqa: F811
    """GNOME leaves temporary files alone on a PC with systemd: the button said done and nothing happened."""
    monkeypatch.setattr(read_system, "SYSTEMD", str(tmp_path if systemd else tmp_path / "none"), raising=False)

    async def go():
        assert bool((await one(machine, "privacy", "temp.delete")).get("absent")) is systemd
        if systemd:
            with pytest.raises(VpcError) as error:
                await set_(machine, "temp.delete", True)
            assert error.value.code == "not_supported"
        else:
            await set_(machine, "temp.delete", True)
        assert any("RemoveTempFiles" in argv for argv in machine.ran) is not systemd
    run(go())


def test_reset_goes_back_to_the_default_and_refuses_what_has_none(machine):  # noqa: F811
    async def go():
        await set_(machine, "ws.count", 9)
        await settings.reset(machine.ctx, {"id": "ws.count"})
        assert (await one(machine, "multitasking", "ws.count"))["value"] == 4
        for row_id in ("power.mode", "trash.empty", "accounts"):
            with pytest.raises(VpcError) as error:
                await settings.reset(machine.ctx, {"id": row_id})
            assert error.value.code == "bad_args", row_id
    run(go())


def test_the_list_says_which_rows_have_no_default_to_go_back_to(machine):  # noqa: F811
    """The app offers "Reset to the default" on every row that can be changed; these rows would only refuse it."""
    without = {}
    for panel in ("dock", "mouse", "region", "multitasking"):
        without |= {row["id"]: row["default"] for row in run(listed(machine, panel)) if "default" in row}
    assert set(without) >= {"dock", "language"} and set(without.values()) == {False}
    assert not {"ws.count", "speed", "clock24", "accounts", "time"} & set(without)     # with a default, or nothing to reset


@pytest.mark.parametrize("row_id,value,code", [
    ("no.such.row", True, "not_found"), ("a.motion", "yes", "bad_args"), ("a.motion", 1, "bad_args"),
    ("ws.count", 99, "bad_args"), ("ws.count", 0, "bad_args"), ("ws.count", 2.5, "bad_args"),
    ("speed", float("inf"), "bad_args"), ("speed", -2, "bad_args"),
    ("style", "neon", "bad_args"), ("pinned", ["evil.desktop"], "bad_args"), ("pinned", "x", "bad_args"),
    ("a.cross.color", "red; rm", "bad_args"), ("power.mode", "performance", "bad_args"),
    ("accounts", "x", "bad_args"), ("trash.empty", False, "bad_args"), ("suspend.ac", "nothing", "not_supported"),
    ("custom", [{"name": "a", "command": "b\nc", "binding": ""}], "bad_args"),
    ("custom", [{"name": "a", "command": "b", "binding": "x y"}], "bad_args"),
    ("custom", [{"name": f"a{n}", "command": "b", "binding": ""} for n in range(41)], "bad_args"),
    ("shortcuts.wm.close", [f"<Super>F{n}" for n in range(101)], "bad_args"),
])
def test_settings_set_takes_only_a_row_of_the_list_and_a_value_of_its_kind(machine, row_id, value, code):  # noqa: F811
    with pytest.raises(VpcError) as error:
        run(set_(machine, row_id, value))
    assert error.value.code == code


@pytest.mark.parametrize("change", ["set", "reset"])
def test_a_way_back_puts_the_value_back_that_he_had_set_himself(machine, monkeypatch, change):  # noqa: F811
    """Not the default: a text of 125 % that he needs must not end at 100 % because a try was not kept."""
    steps = {}

    async def guard(ctx, kind, what, seconds, save, apply, restore, keep=None):
        steps.update(saved=await save(), restore=restore)
        await apply()
        return {"id": "c1"}
    monkeypatch.setattr("vpc.agent.context.Ctx.guard", guard)
    size = {"op": "read", "schema": "org.gnome.desktop.interface", "key": "text-scaling-factor"}

    async def go():
        await read.gs.batch(machine.ctx, [size | {"op": "write", "value": 1.25}])
        if change == "set":
            await set_(machine, "a.text", 1.5)
        else:
            await settings.reset(machine.ctx, {"id": "a.text"})
        assert (await one(machine, "accessibility", "a.text"))["value"] == (1.5 if change == "set" else 1.0)
        await steps["restore"](machine.ctx, steps["saved"])
        found, = await read.gs.batch(machine.ctx, [size])
        assert found["value"] == 1.25 and found["user"] is True
    run(go())


def test_a_value_that_is_no_json_is_refused(machine):  # noqa: F811
    with pytest.raises(VpcError) as error:
        run(settings.set_(machine.ctx, {"id": "a.motion", "value": "{"}))
    assert error.value.code == "bad_args"


def test_a_value_that_the_pc_does_not_keep_is_said(machine, monkeypatch):  # noqa: F811
    async def refuses(ctx, ops, env=None):
        return [{"ok": True, "value": True, "type": "b", "user": False, "writable": True} for _ in ops]
    monkeypatch.setattr(write.gs, "batch", refuses)

    with pytest.raises(VpcError, match="did not keep"):
        run(set_(machine, "a.motion", False))


def test_a_choice_that_is_no_key_of_gnome_still_offers_every_choice(machine):  # noqa: F811
    row = run(one(machine, "privacy", "report"))
    assert row["value"] == "ask" and [o["v"] for o in row["options"]] == ["never", "ask", "auto"]


def test_setting_the_wallpaper_that_is_none_is_not_a_crash(machine):  # noqa: F811
    async def go():
        await read.gs.batch(machine.ctx, [{"op": "write", "schema": "org.gnome.desktop.background", "key": key,
                                           "value": ""} for key in ("picture-uri", "picture-uri-dark")
                                          if gnome_has("org.gnome.desktop.background", key)])
        await set_(machine, "wallpaper", "")
        assert (await one(machine, "appearance", "wallpaper"))["value"] == ""
    run(go())


def test_a_full_disk_leaves_no_half_history_behind(machine, monkeypatch):  # noqa: F811
    data = machine.tmp / "data"
    (data / "recently-used.xbel").write_text("<xbel/>")

    def full(*_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr("os.replace", full)
    with pytest.raises(VpcError) as error:
        run(set_(machine, "history.clear", True))
    assert error.value.code == "failed"
    assert (data / "recently-used.xbel").read_text() == "<xbel/>"
    assert [one.name for one in data.iterdir() if one.name.startswith(".")] == []


def test_two_changes_at_once_take_turns(machine, monkeypatch):  # noqa: F811
    """Each writes and reads back; one in between the other would be called refused, or mix a shortcut of two."""
    real, running, most = write.gs.batch, [], []

    async def watched(ctx, ops, env=None):
        writes = any(op["op"] == "write" for op in ops)
        if writes:
            running.append(1)
            most.append(len(running))
            await asyncio.sleep(0.05)
        try:
            return await real(ctx, ops, env)
        finally:
            if writes:
                running.pop()
    monkeypatch.setattr(write.gs, "batch", watched)

    async def go():
        await asyncio.gather(set_(machine, "ws.count", 3), set_(machine, "ws.count", 5))
    run(go())
    assert most == [1, 1]


def test_the_security_level_is_said_in_words_and_an_unfinished_one_is_left_out(machine):  # noqa: F811
    for said, shown in (("HSI:2! (v1.9.24)", "Basic protection (level 2), with warnings"),
                        ("HSI:0 (v1.7.9)", "Hardly any protection (level 0)"), ("HSI:1", "Minimal protection (level 1)"),
                        ("HSI:4+ (v1.5.7)", "Extended protection (level 4)")):
        machine.bus["HostSecurityId"] = said
        assert run(one(machine, "privacy", "security"))["value"] == shown, said
    machine.bus["HostSecurityId"] = "HSI-INVALID:chassis[0x17]"             # fwupd of Ubuntu 22.04 on some boards
    assert "security" not in {r["id"] for r in run(listed(machine, "privacy"))}


def test_every_call_reads_again_so_a_change_at_the_pc_shows(machine):  # noqa: F811
    async def go():
        assert (await one(machine, "mouse", "natural"))["value"] is False
        await read.gs.batch(machine.ctx, [{"op": "write", "schema": "org.gnome.desktop.peripherals.mouse",
                                           "key": "natural-scroll", "value": True}])
        assert (await one(machine, "mouse", "natural"))["value"] is True
    run(go())
