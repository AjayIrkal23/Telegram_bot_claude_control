"""Style and colour share one theme name, so each has to leave the other alone; and what a page sends back unchanged, or
sends wrong, is answered in words."""
import json

import pytest
from data.desktop.listing import gnome_has, machine, one, run, set_  # noqa: F401  (machine is a fixture)

from vpc.agent.areas import settings
from vpc.agent.areas.settings_rows import ROWS
from vpc.agent.context import VpcError
from vpc.agent.desktop import gs, themes, write

DI = "org.gnome.desktop.interface"
GTK, ICONS, SCHEME = (DI, "gtk-theme", None), (DI, "icon-theme", None), (DI, "color-scheme", None)
OLDER = pytest.mark.skipif(gnome_has(DI, "accent-color"), reason="this GNOME has an accent colour of its own")


async def themed(machine, gtk, icons, scheme="default"):  # noqa: F811
    await gs.batch(machine.ctx, [gs.op("write", GTK, value=gtk), gs.op("write", ICONS, value=icons),
                                 gs.op("write", SCHEME, value=scheme)])


async def names(machine) -> list:  # noqa: F811
    return [found["value"] for found in await gs.batch(machine.ctx, [gs.op("read", one) for one in
                                                                     (GTK, ICONS, SCHEME)])]


@pytest.fixture(autouse=True)
def yaru(monkeypatch):
    monkeypatch.setattr(themes, "variants", lambda: ["", "blue", "purple", "red"])


def test_a_server_names_its_lack_of_a_desktop_at_every_desktop_setting(machine):  # noqa: F811
    machine.ctx.app.dispatch.caps = {"gnome": False}
    keyed = {row.id for row in ROWS if row.keys}
    found = [one for one in run(settings.listing(machine.ctx, {"panel": "power"})) if one["id"] in keyed]
    assert found and all(one["absent"] == "mercy has no desktop." and one["value"] is None for one in found), found


def test_the_default_style_keeps_his_colour(machine):  # noqa: F811
    async def go():
        await themed(machine, "Yaru-purple-dark", "Yaru-purple", "prefer-dark")
        await settings.reset(machine.ctx, {"id": "style"})
        assert await names(machine) == ["Yaru-purple", "Yaru-purple", "default"]
    run(go())


@OLDER
def test_the_default_colour_keeps_dark(machine):  # noqa: F811
    machine.env["XDG_CURRENT_DESKTOP"] = "ubuntu:GNOME"             # whose default theme is Yaru

    async def go():
        await themed(machine, "Yaru-purple-dark", "Yaru-purple-dark", "prefer-dark")
        await settings.reset(machine.ctx, {"id": "accent.g"})
        assert await names(machine) == ["Yaru-dark", "Yaru-dark", "prefer-dark"]
    run(go())


@OLDER
def test_choosing_the_theme_that_is_set_changes_nothing(machine):  # noqa: F811
    """A theme that is not Ubuntu's stands first in the list, and no Yaru of that name exists."""
    async def go():
        await themed(machine, "Adwaita", "Adwaita")
        row = await one(machine, "appearance", "accent.g")
        assert row["value"] == "Adwaita" and "Adwaita" in [o["v"] for o in row["options"]]
        await set_(machine, "accent.g", "Adwaita")
        assert (await names(machine))[:2] == ["Adwaita", "Adwaita"]
    run(go())


@OLDER
@pytest.mark.parametrize("gtk,icons,after", [
    ("Yaru-dark", "Papirus", ["Yaru-blue-dark", "Papirus"]),        # his own icons stay
    ("Yaru", "Yaru", ["Yaru-blue", "Yaru-blue"]), ("Arc", "Papirus", ["Yaru-blue", "Yaru-blue"])])
def test_a_colour_leaves_icons_of_another_maker_alone(machine, gtk, icons, after):  # noqa: F811
    async def go():
        await themed(machine, gtk, icons)
        await set_(machine, "accent.g", "blue")
        assert (await names(machine))[:2] == after
    run(go())


def job(row_id, value, *got):
    row = next(one for one in ROWS if one.id == row_id)
    return write.Job(None, {}, row, value, [{"ok": True, "value": one} for one in got])


def test_the_accent_colour_names_only_themes_that_exist():
    """Gtk has a theme Adwaita-dark, the icons have none."""
    ops = run(write.accent(job("accent", "blue", "orange", "Adwaita-dark", "Adwaita")))
    assert {op["key"]: op["value"] for op in ops} | {"gtk-theme": "Adwaita-dark", "icon-theme": "Adwaita"} == {
        "accent-color": "blue", "gtk-theme": "Adwaita-dark", "icon-theme": "Adwaita"}
    assert all(op["value"] != "Adwaita-dark" for op in ops if op["key"] == "icon-theme")
    ops = run(write.accent(job("accent", "blue", "orange", "Yaru-dark", "Yaru-dark")))
    assert [op["value"] for op in ops] == ["blue", "Yaru-blue-dark", "Yaru-blue-dark"]


@pytest.mark.parametrize("row_id", ["speed", "ws.count", "blank", "a.text"])
@pytest.mark.parametrize("text", ["1" + "0" * 400, "-1" + "0" * 400, "1e999", "NaN"])
def test_a_number_beyond_all_bounds_is_refused_in_words(machine, row_id, text):  # noqa: F811
    with pytest.raises(VpcError) as error:
        run(settings.set_(machine.ctx, {"id": row_id, "value": text}))
    assert error.value.code == "bad_args"


def test_the_helper_refuses_a_number_that_no_double_holds(machine):  # noqa: F811
    wide, after = run(gs.batch(machine.ctx, [gs.op("write", (DI, "text-scaling-factor", None), value=10 ** 400),
                                             gs.op("read", GTK)]))
    assert wide == {"ok": False, "why": "type"} and after["ok"]


@pytest.mark.parametrize("said,value", [("en_US", "en_US.utf8"), ("en_US.UTF-8", "en_US.utf8"), ("xx_YY", "xx_YY"),
                                        ("", "")])
def test_the_language_stands_once_in_its_list(machine, said, value):  # noqa: F811
    """AccountsService of Ubuntu answers without the encoding, which `locale -a` names."""
    machine.bus["Language"] = said
    row = run(one(machine, "region", "language"))
    labels = [o["label"] for o in row["options"]]
    assert row["value"] == value and len(labels) == len(set(labels)), labels
    assert not [o for o in row["options"] if o["v"].startswith("C.")], labels      # `locale -a` names it, it is none


@pytest.mark.parametrize("named,said", [
    ([], {"absent": "It cannot be read."}), (["Virtio GPU", "NVIDIA RTX A5000"], {"value": "Virtio GPU, NVIDIA RTX A5000"})])
def test_about_shows_the_graphics_that_identity_names(machine, monkeypatch, named, said):  # noqa: F811
    monkeypatch.setattr("vpc.agent.system.gpu.names", lambda: named)      # lspci is asked in there
    assert said.items() <= run(one(machine, "about", "about.gpu")).items()


@pytest.mark.parametrize("said,now", [("en_IN", "en_IN"), ("", "C.UTF-8"), ("de", "de_DE.UTF-8"), ("zz", "C.UTF-8")])
def test_formats_like_the_language_reach_the_account_too(machine, said, now):  # noqa: F811
    """The account keeps a copy of his choice, which the next sign-in reads; the key alone would leave it German.
    AccountsService takes a locale only, and keeps a language without its country."""
    machine.bus["Language"] = said
    machine.env["LANG"] = "C.UTF-8"
    machine.answers.append((["/usr/share/language-tools/language2locale"],
                            (0, "de_DE.UTF-8\n" if said == "de" else "\n", "")))

    async def go():
        await settings.reset(machine.ctx, {"id": "formats"})        # never set: nothing to take back
        assert not [argv for argv in machine.ran if "SetFormatsLocale" in argv]
        await set_(machine, "formats", "de_DE.utf8")
        await settings.reset(machine.ctx, {"id": "formats"})
        assert [argv[-1] for argv in machine.ran if "SetFormatsLocale" in argv] == ["de_DE.utf8", now]
        assert (await one(machine, "region", "formats"))["value"] == ""
    run(go())


@pytest.mark.skipif(not gnome_has("org.gnome.shell.extensions.dash-to-dock", "multi-monitor"),
                    reason="not here: the dock of Ubuntu")
def test_the_main_monitor_can_be_chosen_again_after_every_monitor(machine):  # noqa: F811
    async def go():
        await set_(machine, "dock.screens", "all")
        assert "primary" in [o["v"] for o in (await one(machine, "dock", "dock.screens"))["options"]]
        await set_(machine, "dock.screens", "primary")
        assert (await one(machine, "dock", "dock.screens"))["value"] == "primary"
    run(go())


def test_one_long_command_from_the_pc_does_not_block_the_other_shortcuts(machine):  # noqa: F811
    """At the PC a command may be as long as he likes; only what is new from the app is measured."""
    long = {"name": "Backup", "command": "tar " + "x" * 600, "binding": "<Super>b"}
    new = {"name": "Terminal", "command": "gnome-terminal", "binding": "<Super>t"}
    mk = "org.gnome.settings-daemon.plugins.media-keys"
    path = f"/{mk.replace('.', '/')}/custom-keybindings/custom0/"
    ops = [gs.op("write", (f"{mk}.custom-keybinding", name, path), value=value) for name, value in long.items()]

    async def go():
        done = await gs.batch(machine.ctx, [*ops, gs.op("write", (mk, "custom-keybindings", None), value=[path])])
        assert all(one["ok"] for one in done)
        await set_(machine, "custom", [long, new])
        assert (await one(machine, "keyboard", "custom"))["value"] == [long, new]
        with pytest.raises(VpcError) as error:
            await set_(machine, "custom", [long | {"command": long["command"] + "y"}, new])
        assert error.value.code == "bad_args"
        assert json.dumps((await one(machine, "keyboard", "custom"))["value"]) == json.dumps([long, new])
    run(go())
