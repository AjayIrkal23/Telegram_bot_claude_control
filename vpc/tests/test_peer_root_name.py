"""The name of another PC in vpc-root (contracts 27.4, 27.8): none takes that of another one, he hears of each new one, and a
PC that keeps or changes its name honestly goes on as before. The names of the bot's list are the agent's (test_peer_name.py)."""
import pytest

from vpc.root.auth.peers import Peers
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.test_peer_root_join import says
from vpc.tests.test_peer_root_lab import files
from vpc.tests.test_peer_root_list import card, pair

LAB, STUDIO = "pc-lab.docketrun.in", "pc-studio.docketrun.in"


def third(home, *others: dict) -> None:
    """One more PC that is joined with `home`. others: then it is the one that invited, and its page lists them all."""
    [first] = home.core.peers.all.values()
    lists = {"shared": False, "inviter": False, "page": "theirs", "others": list(others)} if others else {}
    home.core.peers.save({**home.core.peers.all, LAB: {**first, "name": "lab", **lists}})


def told(it) -> list[str]:
    return [text for text in it.said if "calls itself" in text]


@pytest.mark.parametrize("name", ["mercy", "lab", "studio"], ids=["this PC", "a joined one", "one of the page that lists all"])
@scenario
async def test_a_pc_that_takes_the_name_of_another_keeps_its_own(lab, name):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        third(home, {"name": "studio", "host": STUDIO, "system": "linux", "shared": False})
        home.said.clear()
        for _ in range(3):                                          # with each card
            error = await says(lambda: home.core.peers.card(new.host, card(new.host, True, name=name, wake="aa:bb:cc:dd:ee:ff")))
            assert (error.code, error.msg) == ("refused", f"Another of your PCs is called {name}.")
        entry = home.core.peers.all[new.host]
        assert (entry["name"], entry["letter"], entry["wake"]) == ("girni", "G", "aa:bb:cc:dd:ee:ff")     # still joined, all else counts
        assert [row["name"] for row in files(home, "pcs.json")["peers"]] == ["girni", "lab"]
        assert home.said == [] and home.audit("pc_name") == []


@scenario
async def test_a_refused_name_does_not_hide_that_others_use_it_now(lab):
    async with lab() as one, lab() as two:
        home, new = await pair(lab, one, two)
        await says(lambda: home.core.peers.card(new.host, card(new.host, True, name="mercy")))
        assert home.core.peers.all[new.host]["shared"] is True and home.core.peers.all[new.host]["name"] == "box"


@scenario
async def test_a_new_free_name_is_taken_and_told_once(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        home.said.clear()
        for _ in range(3):
            home.core.peers.card(new.host, card(new.host, True, name="workbench"))
        assert home.core.peers.all[new.host]["name"] == "workbench"
        assert home.said == ["girni calls itself workbench now. If that was not you, take it off the list."]
        [line] = home.audit("pc_name")
        assert line["detail"] == {"name": "workbench", "was": "girni", "host": new.host}
        home.core.peers = Peers(home.core)                          # a start of vpc-root
        home.core.peers.card(new.host, card(new.host, True, name="workbench"))
        assert len(home.said) == 1 == len(home.audit("pc_name"))
        await home.settle(lambda: any("calls itself" in text for text in home.telegram.texts()))


@scenario
async def test_a_pc_that_changes_its_name_all_the_time_does_not_fill_the_chat(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        for number in range(20):
            home.core.peers.card(new.host, card(new.host, True, name=f"lab{number}"))
        assert (await says(lambda: home.core.peers.card(new.host, card(new.host, True, name="lab20")))).code == "busy"
        assert len(told(home)) == 20 == len(home.audit("pc_name"))
        assert home.core.peers.all[new.host]["name"] == "lab19"     # a name of which he did not hear does not count


@scenario
async def test_set_up_again_under_its_old_name_says_nothing(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        # the page that lists all still has it under the address of before: that is no other PC
        third(home, {"name": "girni", "host": "pc-old.docketrun.in", "system": "linux", "shared": True})
        home.said.clear()
        home.core.peers.card(new.host, card(new.host, True, build="2027-01-02.1"))
        entry = home.core.peers.all[new.host]
        assert (entry["name"], entry["away"]) == ("girni", False) and home.said == [] == home.audit("pc_name")


@scenario
async def test_two_that_start_at_the_same_time_each_keep_or_get_their_name(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        third(home)
        home.said.clear()
        for host, name in ((new.host, "girni"), (LAB, "lab")) * 2:
            home.core.peers.card(host, card(host, True, name=name))
        assert home.said == []
        # girni is set up as "lab" and lab as "attic"; the card of the first one comes first
        assert (await says(lambda: home.core.peers.card(new.host, card(new.host, True, name="lab")))).code == "refused"
        home.core.peers.card(LAB, card(LAB, True, name="attic"))
        home.core.peers.card(new.host, card(new.host, True, name="lab"))        # its next card, five minutes later
        assert [entry["name"] for entry in home.core.peers.all.values()] == ["lab", "attic"] and len(told(home)) == 2
