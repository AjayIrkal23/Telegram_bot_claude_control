"""Whose page shows both (contracts 27.1): the page of a shared PC is never accepted by a PC that is his alone, in
all four mixtures and whatever he answers at the new PC."""
import pytest

from vpc.root.auth.peers import page_rule
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.test_peer_root_lab import files, join, peered

MIXTURES = [(False, False), (False, True), (True, False), (True, True)]


@pytest.mark.parametrize("mine", [False, True])
@pytest.mark.parametrize("theirs", [False, True])
def test_the_rule(mine, theirs):
    for inviter in (False, True):
        here, there = page_rule(mine, theirs, inviter), page_rule(theirs, mine, not inviter)
        assert {here, there} == {"mine", "theirs"}          # one page lists both, never two, never none
        if not mine and theirs:
            assert here == "mine"                           # the shared one's page is not accepted by his own
        if mine == theirs:
            assert here == ("mine" if inviter else "theirs")


@pytest.mark.parametrize("shared_home,shared_new", MIXTURES)
def test_the_page_of_a_shared_pc_is_never_accepted_by_one_of_his_alone(lab, shared_home, shared_new):
    @scenario
    async def run():
        async with lab(shared=shared_home) as one, lab(shared=shared_new) as two:
            home, new = peered(one), peered(two)
            rename(new, "box", "pc-box.docketrun.in")
            assert join(home, new, others_use_it=shared_home)["peer"]["host"] == home.host
            listing, other = (new, home) if shared_home and not shared_new else (home, new)
            for it, peer, accepts in ((listing, other, False), (other, listing, True)):
                entry = it.core.peers.all[peer.host]
                assert entry["page"] == ("theirs" if accepts else "mine")
                origins = [f"https://{peer.host}"] * accepts + [f"https://{it.host}"]
                assert it.core.peers.origins() == files(it, "pcs.json")["origins"] == origins
                names = [pc["name"] for pc in files(it, "page.json")["pcs"]]
                assert names == ([it.core.config.pc] if accepts else [it.core.config.pc, peer.core.config.pc])
                assert files(it, "page.json")["home"] == (peer.host if accepts else None)
            if shared_home != shared_new:
                alone = home if not shared_home else new
                assert len(alone.core.peers.origins()) == 1

    run()


def test_others_use_the_inviting_pc_although_it_says_it_is_alone(lab):
    """What the line says about its PC never opens more than he says at the new one."""
    @scenario
    async def run():
        async with lab() as one, lab() as two:
            home, new = peered(one), peered(two)
            rename(new, "box", "pc-box.docketrun.in")
            assert join(home, new, others_use_it=True)["peer"]
            entry = new.core.peers.all[home.host]
            assert (entry["shared"], entry["page"], entry["claims_alone"]) == (True, "none", "refused")
            assert new.core.peers.origins() == [f"https://{new.host}"]

    run()


def rename(it, name: str, host: str) -> None:
    """Both labs of one kind are the same PC by name; the second one gets another."""
    it.core.config.pc, it.core.config.host, it.host = name, host, host
