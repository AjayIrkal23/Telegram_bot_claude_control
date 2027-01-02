"""A web login that has ended because its PC belongs with one of his alone stays ended (contracts 29, line 25.1): the
password was typed on a shared PC, and nothing that changes later brings it back."""
import json

import pytest

from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import browser_of, sign_in, with_login
from vpc.tests.test_peer_root_lab import join, peered
from vpc.tests.test_peer_root_list import card


@pytest.mark.parametrize("gone", [
    lambda box, home: box.core.peers.forget("mercy", "taken off"),
    lambda box, home: box.core.peers.card(home.host, card(home.host, True, name="mercy")),     # "others use me now"
], ids=["taken off", "it says others use it"])
@scenario
async def test_the_password_of_a_shared_pc_does_not_come_back(lab, gone):
    async with lab() as one, lab(shared=True) as two_:
        box, home = peered(two_), peered(one)
        await with_login(box)
        web = browser_of(box, page="girni")
        await sign_in(box, web)
        assert (await web.auth())["look_until"]
        join(box, home)
        gone(box, home)
        state = box.core.login.state()
        assert (state["set"], state["belongs_to"], state["user"] != "") == (False, None, True)
        assert (await web.auth())["look_until"] is None
        await refused(sign_in(box, browser_of(box, "other", page="girni")), "wrong_login")
        assert len([text for text in box.said if "has ended" in text]) == 1


async def _restart(home):
    await home.again()          # the setup restarts vpc-root before it says `reload`


async def _reload(home):
    await home.admin("reload")


@pytest.mark.parametrize("told", [_restart, _reload], ids=["restart", "reload"])
@scenario
async def test_the_same_when_this_pc_itself_becomes_shared(lab, told):
    async with lab() as one, lab() as two_:
        home, desk = peered(one), peered(two_)
        desk.core.config.pc, desk.core.config.host, desk.host = "lab", "pc-lab.docketrun.in", "pc-lab.docketrun.in"
        await with_login(home)
        join(home, desk)
        assert home.core.login.state()["set"] is True
        for shared in (True, False):                        # and back to his alone: still no old password
            home.settings["shared"] = shared
            (home.folder / "root.json").write_text(json.dumps(home.settings))
            await told(home)
            assert home.core.login.state()["set"] is False
        await home.settle(lambda: any("has ended" in text for text in home.telegram.texts()))
