"""What the agent itself says a PC has (contracts 29, line 5.1), and what it answers where something is missing."""
import asyncio
from types import SimpleNamespace

import pytest

from vpc.agent import dispatch
from vpc.common import registry
from vpc.common.protocol import VpcError


def agent(monkeypatch, tmp_path, programs: tuple, socket: bool, areas: dict) -> dispatch.Dispatch:
    async def desktop():
        return True

    async def caps(ctx):
        return areas

    monkeypatch.setattr(dispatch.env, "desktop", desktop)
    monkeypatch.setattr(dispatch.shutil, "which", lambda name: f"/usr/bin/{name}" if name in programs else None)
    monkeypatch.setattr(dispatch, "CUPS", str(tmp_path / "cups.sock"))
    if socket:
        (tmp_path / "cups.sock").touch()
    app = SimpleNamespace(config={}, shared=False, pc="attic", ctx=None, areas=SimpleNamespace(caps=caps))
    return dispatch.Dispatch(app)


@pytest.mark.parametrize("programs,socket,has", [
    (("gnome-shell", "lpstat"), True, (True, True)), ((), True, (False, False)), (("lpstat",), False, (False, False))])
def test_a_desktop_and_a_print_service_are_looked_for(monkeypatch, tmp_path, programs, socket, has):
    caps = asyncio.run(agent(monkeypatch, tmp_path, programs, socket, {}).ask_caps())
    assert (caps["gnome"], caps["printing"]) == has


@pytest.mark.parametrize("act,told", [
    ("sys.autologin", "attic has no desktop."), ("print.pause", "attic has no print service."),
    ("sound.test", "attic has no sound card.")])
def test_what_is_missing_is_said_in_the_words_of_the_contract(monkeypatch, tmp_path, act, told):
    core = agent(monkeypatch, tmp_path, (), False, {"sound_out": False})
    with pytest.raises(VpcError) as refused:
        asyncio.run(core._need(registry.load()[act]["needs"]))
    assert (refused.value.code, str(refused.value)) == ("not_supported", told)


@pytest.mark.parametrize("programs,told", [((), "attic has no desktop."),
                                           (("gnome-shell",), "Nobody is logged in at the desktop of attic.")])
def test_a_server_is_not_said_to_wait_for_somebody_to_log_in(monkeypatch, tmp_path, programs, told):
    async def nobody():
        return False
    core = agent(monkeypatch, tmp_path, programs, False, {})
    monkeypatch.setattr(dispatch.env, "desktop", nobody)
    with pytest.raises(VpcError) as refused:
        asyncio.run(core._need(["desktop"]))
    assert str(refused.value) == told


def test_an_area_that_reports_one_itself_has_the_last_word(monkeypatch, tmp_path):
    caps = asyncio.run(agent(monkeypatch, tmp_path, ("gnome-shell",), False, {"gnome": False}).ask_caps())
    assert caps["gnome"] is False
