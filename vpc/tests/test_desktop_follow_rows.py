"""What an open page reads when a signal or a key says that something moved: only what that feeds, rows that were not
there before as well, and nothing is said when nothing changed."""
import asyncio
import signal

import pytest
from data.desktop import desktop as fake
from data.desktop.bus import Bus
from data.desktop.page import MUTTER, Page, write

from vpc.agent.desktop import custom

APPLICATION = "org.gnome.desktop.notifications.application"
POWER = ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles", "org.freedesktop.DBus.Properties",
         "PropertiesChanged")
COLOURS = ("org.freedesktop.ColorManager", "/org/freedesktop/ColorManager", "org.freedesktop.ColorManager", "Changed")


@pytest.fixture
def bus(tmp_path):
    with Bus(tmp_path) as made:
        made.dconf()
        yield made


@pytest.fixture
def desk(tmp_path, monkeypatch, bus):
    made = fake.Desk(tmp_path)
    made.env |= bus.env
    fake.install(monkeypatch, made)
    return made


def test_a_signal_reads_only_the_rows_of_that_service_and_says_nothing_when_they_stayed(desk, bus):
    async def go():
        service = bus.service(*POWER)
        page = Page(desk, "power")
        first = await page.event()
        desk.ran.clear()
        service.send_signal(signal.SIGUSR1)                     # nothing changed
        await page.quiet()
        desk.bus["ActiveProfile"] = "performance"               # changed at the PC
        service.send_signal(signal.SIGUSR1)
        assert (await page.event())["settings_rev"] != first["settings_rev"]
        assert not [argv for argv in desk.ran if "suspend.target" in argv]      # the other rows were left alone
        await page.close()
    asyncio.run(go())


def test_other_monitors_are_sent_when_mutter_says_so(desk, bus):
    async def go():
        service = bus.service(*MUTTER)
        page = Page(desk, "displays")
        first = await page.event()
        desk.mutter = [desk.mutter[0] + 1, *desk.mutter[1:]]
        service.send_signal(signal.SIGUSR1)
        assert (await page.event())["serial"] == first["serial"] + 1
        await page.close()
    asyncio.run(go())


def test_a_colour_device_that_changed_is_read_again(desk, bus, monkeypatch):
    async def go():
        service = bus.service(*COLOURS)
        page = Page(desk, "color")
        first = await page.event()
        monkeypatch.setattr(fake, "COLOURS", fake.COLOURS.replace("Enabled:       Yes", "Enabled:       No"))
        service.send_signal(signal.SIGUSR1)
        assert (await page.event())["settings_rev"] != first["settings_rev"]
        await page.close()
    asyncio.run(go())


def test_a_program_that_notifies_for_the_first_time_and_its_keys_are_followed(desk):
    child = "/org/gnome/desktop/notifications/application/org-gnome-calculator/"

    async def go():
        page = Page(desk, "notifications")
        first = await page.event()
        await write(desk, "org.gnome.desktop.notifications", "application-children", ["org-gnome-calculator"])
        second = await page.event()
        assert second["settings_rev"] != first["settings_rev"]
        await write(desk, APPLICATION, "show-banners", False, child)        # a row that was not there before
        assert (await page.event())["settings_rev"] != second["settings_rev"]
        await page.close()
    asyncio.run(go())


def test_a_new_shortcut_of_his_own_is_followed_too(desk):
    path = f"{custom.FOLDER}custom0/"

    async def go():
        page = Page(desk, "keyboard")
        await page.event()
        await write(desk, "org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings", [path])
        second = await page.event()
        await write(desk, custom.SCHEMA, "binding", "<Super>t", path)
        assert (await page.event())["settings_rev"] != second["settings_rev"]
        await page.close()
    asyncio.run(go())
