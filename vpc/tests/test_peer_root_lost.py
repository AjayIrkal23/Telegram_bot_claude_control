"""The PC that listed the others is taken off (contracts 27.1): each of them says its name until they are joined again."""
from vpc.root.auth import invite as module
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.test_peer_root_lab import files, join, peered
from vpc.tests.test_peer_root_list import card


@scenario
async def test_the_pc_that_listed_the_others_is_named_until_they_are_joined_again(lab):
    async with lab() as one, lab(shared=True) as two_, lab() as three:
        home, box, desk = peered(one), peered(two_), peered(three)
        desk.core.config.pc, desk.core.config.host, desk.host = "lab", "pc-lab.docketrun.in", "pc-lab.docketrun.in"
        join(home, box)
        known = {"name": "lab", "host": desk.host, "system": "linux", "shared": False}
        box.core.peers.card(home.host, card(home.host, False, name="mercy", others=[known]))
        state = lambda: module.OPS["peer_state"][0](box.core)
        assert "lost" not in state()
        box.core.peers.forget("mercy", "taken off")
        assert state()["lost"] == "mercy"
        box.core.peers.write()                              # it stays over the next writing of the list
        assert state()["lost"] == "mercy"
        join(box, desk)
        assert "lost" not in state()


@scenario
async def test_a_list_that_cannot_be_read_takes_no_pc_off_the_pages(lab):
    """Browsers forget what page.json lists no longer (27.1), so a lost list must not be published as an empty one."""
    async with lab() as one, lab(shared=True) as two_:
        home, box = peered(one), peered(two_)
        join(home, box)
        before = files(home, "page.json"), files(home, "pcs.json")
        (home.folder / "state" / "peers.json").write_text("{half")
        for _ in range(2):                                  # the second start finds no file at all
            await home.again()
            await home.op("caa", caa=True)                  # what the agent sends when the door has looked
        assert (files(home, "page.json"), files(home, "pcs.json")) == before
        await home.settle(lambda: any("peers.json.broken" in text for text in home.telegram.texts()))


@scenario
async def test_a_listing_pc_with_a_new_address_is_not_lost(lab):
    async with lab() as one, lab(shared=True) as two_:
        home, box = peered(one), peered(two_)
        join(home, box)
        known = {"name": "lab", "host": "pc-lab.docketrun.in", "system": "linux", "shared": False}
        box.core.peers.card(home.host, card(home.host, False, name="mercy", others=[known]))
        box.core.peers.moved(home.host, "pc-moved.docketrun.in", int(box.core.clock.wall()))
        assert "lost" not in module.OPS["peer_state"][0](box.core)
