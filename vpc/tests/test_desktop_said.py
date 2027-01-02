"""What the page says has to be so: a switch that is on works, a page that could not be read is read again, and words in
another language or a folder that does not answer change nothing."""
import asyncio
import json
import threading

import pytest
from data.desktop.bus import Bus
from data.desktop.desktop import COLOURS, Desk, install
from data.desktop.page import Page, write

from vpc.agent.areas import settings
from vpc.agent.context import VpcError
from vpc.agent.desktop import apps, color, follow, gs, notify, sharing, topic, windows

MOUSE = "org.gnome.desktop.peripherals.mouse"
EMPTY = ("RDP:\n\tStatus: disabled\n\tTLS certificate: \n\tView-only: yes\n\tUsername: (empty)\n\tPassword: (empty)\n"
         "VNC:\n\tStatus: disabled\n\tPassword: (empty)\n")
HIDDEN = EMPTY.replace("Username: (empty)\n\tPassword: (empty)", "Username: (hidden)\n\tPassword: (hidden)")


@pytest.fixture
def desk(tmp_path, monkeypatch):
    with Bus(tmp_path) as bus:
        bus.dconf()
        made = Desk(tmp_path, session="x11", pc="girni")
        made.env |= bus.env
        install(monkeypatch, made)
        yield made


def share(desk, service, on):
    asyncio.run(sharing.sharing(desk.ctx, {"service": service, "on": on}))
    return [argv[1:] for argv in desk.ran if argv[0] == "grdctl"]


def test_remote_desktop_without_a_password_is_not_switched_on(desk):
    """GNOME switches it on and then lets nobody in; the page would say On."""
    desk.answers = [(("grdctl", "status"), (0, EMPTY, ""))]
    with pytest.raises(VpcError) as error:
        share(desk, "rdp", True)
    assert error.value.code == "not_supported" and "password" in error.value.msg and "girni" in error.value.msg
    assert not [argv for argv in desk.ran if "enable" in argv]
    assert share(desk, "rdp", False) == [["status"], ["rdp", "disable"]]            # off always works


@pytest.mark.parametrize("said", [(0, HIDDEN, ""), (0, "", ""), (1, "", "no keyring"), (0, "RDP:\n\tStatus: on\n", "")])
def test_only_a_password_that_is_surely_missing_stops_remote_desktop(desk, said):
    desk.answers = [(("grdctl", "status"), said)]
    assert share(desk, "rdp", True)[-1] == ["rdp", "enable"]
    assert not [argv for argv in desk.ran if "--show-credentials" in argv]


def test_the_vnc_password_is_not_asked_for_because_the_pc_itself_asks_there(desk):
    desk.answers = [(("grdctl", "status"), (0, EMPTY, ""))]
    assert share(desk, "vnc", True)[-1] == ["vnc", "enable"]


def test_the_colour_page_reads_the_devices_whatever_the_language_of_the_session(desk, monkeypatch):
    german = COLOURS.replace("Object Path", "Objektpfad").replace("Enabled", "Aktiviert").replace("Yes", "Ja")
    real = desk.run

    async def run(argv, stdin=None, timeout=20, env=None):
        if argv[:2] == ["colormgr", "get-devices"] and (env or {}).get("LC_ALL") != "C.UTF-8":
            return 0, german, ""
        return await real(argv, stdin, timeout, env)
    monkeypatch.setattr("vpc.agent.env.run", run)
    found = asyncio.run(color.devices(desk.ctx, desk.env))
    assert [(one["name"], one["enabled"], len(one["profiles"])) for one in found] == [("Samsung LS24", True, 2)]


def test_an_open_page_that_could_not_be_read_once_is_read_again_soon(desk, monkeypatch):
    """What moved is taken from the listener before the reading, so nobody would say it a second time."""
    monkeypatch.setattr(topic, "SOON", 0.2)

    async def go():
        page = Page(desk, "mouse")
        try:
            first = await page.event()
            real, fail = gs.batch, [1, 1]

            async def twice_not(ctx, ops, env=None):
                if fail and ops and ops[0].get("schema") == MOUSE and ops[0]["op"] == "read":
                    fail.pop()
                    raise VpcError("timeout", "It takes too long.")
                return await real(ctx, ops, env)
            monkeypatch.setattr(gs, "batch", twice_not)
            await write(desk, MOUSE, "natural-scroll", True)
            second = await page.event(20)
            assert not fail and second["settings_rev"] != first["settings_rev"]
        finally:
            await page.close()
    asyncio.run(go())


def test_forwarding_switched_on_one_device_shows_on_the_page_of_another(desk):
    async def go():
        page = Page(desk, "notifications")
        try:
            first = await page.event()
            await notify.forward(desk.ctx, {"on": True})
            assert (await page.event())["settings_rev"] != first["settings_rev"]
        finally:
            await page.close()
            follow.end(desk.ctx.app)
    asyncio.run(go())


def test_a_folder_that_does_not_answer_holds_up_only_who_asked_for_it(desk, monkeypatch):
    """A file on a network drive that is gone: the look at it takes minutes, and the loop of the agent serves all."""
    seen = []
    monkeypatch.setattr(apps.os.path, "exists", lambda path: seen.append(threading.current_thread()) or False)
    with pytest.raises(VpcError):
        asyncio.run(apps.open_(desk.ctx, {"target": "/mnt/nas/a.pdf"}))
    assert seen and threading.main_thread() not in seen


@pytest.mark.parametrize("gone,code,words", [(True, "not_found", "closed already"), (False, "failed", "Shell is busy")])
def test_a_window_that_closes_in_between_is_said_in_words(tmp_path, monkeypatch, gone, code, words):
    """Two devices close the same window, or it closes by itself between the look at the list and the call."""
    desk = Desk(tmp_path)                                   # Wayland, with the extension
    install(monkeypatch, desk)
    real = desk.run

    async def run(argv, stdin=None, timeout=20, env=None):
        if "extension.py" in argv[-1] and json.loads(stdin)["method"] == "Close":
            desk.windows = [] if gone else desk.windows
            return 1, "", "no such window\n" if gone else "Shell is busy\n"
        return await real(argv, stdin, timeout, env)
    monkeypatch.setattr("vpc.agent.env.run", run)
    with pytest.raises(VpcError) as error:
        asyncio.run(windows.close(desk.ctx, {"id": 11}))
    assert error.value.code == code and words in error.value.msg


@pytest.mark.parametrize("slow", [False, True])
def test_a_helper_that_does_not_answer_is_said_in_words(tmp_path, monkeypatch, slow):
    """The page shows the line: it names what was asked, never the script or the interpreter that ran it."""
    desk = Desk(tmp_path)
    install(monkeypatch, desk)

    async def run(argv, stdin=None, timeout=20, env=None):
        if slow:
            raise VpcError("timeout", "python3 did not answer within 20 s.")
        return 1, "", ""
    monkeypatch.setattr("vpc.agent.env.run", run)
    with pytest.raises(VpcError) as error:
        asyncio.run(gs.batch(desk.ctx, [{"op": "read"}]))
    assert (error.value.code, error.value.msg) == ("timeout" if slow else "failed", "The settings of mercy did not answer.")


@pytest.mark.parametrize("session,words", [("wayland", "Wayland"), ("tty", "Nobody"), ("", "Nobody")])
def test_the_switch_for_fractional_scales_says_why_it_is_missing(desk, session, words):
    desk.env["XDG_SESSION_TYPE"] = session
    rows = {row["id"]: row for row in asyncio.run(settings.listing(desk.ctx, {"panel": "displays"}))}
    assert words in rows["frac"]["absent"]
