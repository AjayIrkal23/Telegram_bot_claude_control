"""Joining with a name that another PC has (contracts 27.3, 27.5): refused on both sides, and the way through for a PC that
was set up again with a new key while its old entry still stands there."""
import json
from types import SimpleNamespace

import pytest

from vpc.common.protocol import b64u, unb64u
from vpc.install import verify
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.test_peer_root_join import decoded, mac, says
from vpc.tests.test_peer_root_lab import answer, files, invite, join, peered
from vpc.tests.test_peer_root_list import card
from vpc.tests.test_peer_root_name import LAB, STUDIO, third

NEWER = "pc-newer.docketrun.in"


def taken(name: str, which: str = "this PC") -> str:
    return (f"Another of your PCs is called {name}. If it is the same PC after a new setup, take the old one off the list "
            f"first; otherwise give {which} another name.")


def called(it, name: str, host: str):
    it.core.config.pc, it.core.config.host, it.host = name, host, host
    return it


def left(it) -> dict:
    """What a joining writes: none of it may stay after a refusal."""
    return {"peers": it.core.peers.all, "devices": dict(it.core.devices.all), "pcs": files(it, "pcs.json"),
            "joining": (it.folder / "state" / "joining.json").exists()}


@pytest.mark.parametrize("name, which", [("girni", "this PC"), ("lab", "one of the two"), ("studio", "one of the two")],
                         ids=["this PC", "a joined one", "one of the page that lists all"])
@scenario
async def test_an_invitation_from_a_pc_with_a_taken_name_is_refused(lab, name, which):
    async with lab() as one, lab(shared=True) as two, lab() as three:
        home, new, late = peered(one), peered(two), called(peered(three), name, NEWER)
        join(home, new)
        third(new, {"name": "studio", "host": STUDIO, "system": "linux", "shared": False})
        new.core.peers.write()
        before = left(new)
        error = await says(lambda: new.core.invites.start(invite(late), False))
        assert (error.code, error.msg) == ("refused", taken(name, which))
        assert left(new) == before
        status = await new.admin("status")
        assert status["joining"]["name"] == name
        row = verify._peer(SimpleNamespace(admin=lambda cmd: status))           # the last page of the setup
        assert (row["state"], row["why"]) == ("fails", error.msg)


@pytest.mark.parametrize("name", ["lab", "mercy"], ids=["a joined one", "the inviting PC"])
@scenario
async def test_a_pc_that_joins_with_a_taken_name_is_refused_and_reads_what_to_do(lab, name):
    async with lab() as one, lab(shared=True) as two, lab(shared=True) as three:
        home, new, late = peered(one), peered(two), called(peered(three), "box", NEWER)
        join(home, new)
        third(home)
        late.core.invites.start(invite(home), False)
        late.core.config.pc = name                              # its own side has looked already: the other one decides
        home.said.clear()
        before = left(home)
        refusal = answer(home, late)
        assert (refusal["code"], refusal["msg"]) == ("refused", taken(name)) and refusal["mac"]
        assert left(home) == before and home.said == []
        late.core.invites.join_end(refusal)
        assert late.core.peers.all == {} and late.core.invites.pending()["joining"]["error"] == (
            f"mercy said no: another of your PCs is called {name}. If it is the same PC after a new setup, take the old one "
            "off the list first; otherwise give this PC another name: sudo vpc setup --change name. Then join with a new "
            "invitation: sudo vpc setup --change join.")


@scenario
async def test_the_invited_pc_set_up_again_gets_through_when_its_old_entry_is_off_the_list(lab):
    async with lab() as one, lab(shared=True) as two, lab(shared=True) as three:
        home, old, new = peered(one), peered(two), called(peered(three), "girni", NEWER)
        join(home, old)
        line = invite(home)
        new.core.invites.start(line, False)
        refusal = answer(home, new)
        assert refusal["msg"] == taken("girni")
        new.core.invites.join_end(refusal)
        assert list(home.core.peers.all) == [old.host] and new.core.peers.all == {}
        assert "girni" in decoded(line)["names"]                # a setup that is asked for the name refuses it too
        home.core.peers.forget("girni", "taken off")
        again = invite(home)
        assert decoded(again)["names"] == ["mercy"]
        assert join(home, new, line=again)["peer"] == {"name": "mercy", "host": home.host}
        assert [(host, entry["name"]) for host, entry in home.core.peers.all.items()] == [(NEWER, "girni")]
        assert home.core.peers.all[NEWER]["root_pub"] == b64u(new.core.key.public) != b64u(old.core.key.public)
        assert new.core.invites.pending()["joining"] is None


@scenario
async def test_the_invitation_that_was_refused_still_counts_after_the_old_entry_is_gone(lab):
    async with lab() as one, lab(shared=True) as two, lab(shared=True) as three:
        home, old, new = peered(one), peered(two), called(peered(three), "girni", NEWER)
        join(home, old)
        line = invite(home)
        new.core.invites.start(line, False)
        new.core.invites.join_end(answer(home, new))
        home.core.peers.forget("girni", "taken off")
        assert join(home, new, line=line)["peer"] and list(home.core.peers.all) == [NEWER]


@scenario
async def test_the_inviting_pc_set_up_again_gets_through_when_its_old_entry_is_off_the_list(lab):
    async with lab() as one, lab(shared=True) as two, lab() as three:
        old, girni, new = peered(one), peered(two), called(peered(three), "mercy", NEWER)
        join(old, girni)
        line = invite(new)
        assert (await says(lambda: girni.core.invites.start(line, False))).msg == taken("mercy", "one of the two")
        assert list(girni.core.peers.all) == [old.host]
        girni.core.peers.forget("mercy", "taken off")
        assert join(new, girni, line=line)["peer"] == {"name": "mercy", "host": NEWER}
        assert list(girni.core.peers.all) == [NEWER] and girni.core.invites.pending()["joining"] is None


@scenario
async def test_a_refused_line_does_not_end_a_joining_that_goes_on(lab):
    async with lab() as one, lab(shared=True) as two, lab() as three:
        home, new, late = peered(one), peered(two), called(peered(three), "girni", NEWER)
        new.core.invites.start(invite(home), False)
        await says(lambda: new.core.invites.start(invite(late), False))
        joining = new.core.invites.pending()["joining"]
        assert joining["name"] == "mercy" and "error" not in joining
        assert new.core.invites.join_end(answer(home, new))["peer"]["name"] == "mercy"


@scenario
async def test_its_own_invitation_and_a_known_address_with_another_key_are_refused(lab):
    async with lab() as one, lab(shared=True) as two, lab() as three:
        home, new, late = peered(one), peered(two), peered(three)               # late: at the address of home
        join(home, new)
        own, other = invite(home), invite(late)
        assert (await says(lambda: home.core.invites.start(own, False))).msg == "This PC cannot join itself."
        assert (await says(lambda: new.core.invites.start(other, False))).msg == f"{home.host} is known with another key."
        assert new.core.peers.all[home.host]["root_pub"] == b64u(home.core.key.public)


@scenario
async def test_a_signed_answer_without_a_card_is_no_answer(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = peered(one), peered(two)
        new.core.invites.start(invite(home), False)
        text = json.dumps({"root_pub": b64u(home.core.key.public)})
        k = unb64u(new.core.invites._joining()["k"])
        said = {"t": "join_ok", "card": text, "mac": mac(k, "vpc1 join ok", new.host, text)}
        assert (await says(lambda: new.core.invites.join_end(said))).code == "bad_args"
        assert new.core.invites.join_end(answer(home, new))["peer"]["name"] == "mercy"      # it goes on


@scenario
async def test_joining_anew_at_the_same_address_is_no_clash(lab):
    """Also when the page that lists all names the inviting PC too."""
    async with lab() as one, lab(shared=True) as two:
        home, new = peered(one), peered(two)
        join(home, new)
        third(new, {"name": "mercy", "host": home.host, "system": "linux", "shared": False})
        assert join(home, new)["peer"]["name"] == "mercy"
        new.core.peers.drop(home.host, "test")
        assert join(home, new)["peer"]["name"] == "mercy" and set(new.core.peers.all) == {home.host, LAB}


@scenario
async def test_an_inviting_pc_that_took_a_taken_name_meanwhile_is_joined_under_its_old_one(lab):
    """The name of the line was free; its answer carries a newer one. The joining must not go on for a day."""
    async with lab() as one, lab(shared=True) as two, lab() as three:
        home, new, other = peered(one), peered(two), called(peered(three), "lab", LAB)
        join(other, new)
        new.core.invites.start(invite(home), False)
        home.core.config.pc = "lab"
        assert new.core.invites.join_end(answer(home, new))["peer"] == {"name": "mercy", "host": home.host}
        assert new.core.peers.all[home.host]["name"] == "mercy" and new.core.invites.pending()["joining"] is None
        error = await says(lambda: new.core.peers.card(home.host, card(home.host, False, name="lab")))
        assert error.msg == "Another of your PCs is called lab."
