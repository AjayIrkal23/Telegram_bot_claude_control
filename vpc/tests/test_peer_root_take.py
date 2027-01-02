"""What an invitation line brings with it (contracts 27.3): the device, the login, a new address for a PC that is
listed, and the ops as the agent asks them."""
import json

from vpc.common.protocol import b64u
from vpc.root.auth import invite as module
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import PASSWORD, USER
from vpc.tests.test_peer_root_join import decoded, says, two
from vpc.tests.test_peer_root_lab import invite, join, peered


@scenario
async def test_a_stale_entry_cannot_bring_his_pc_to_accept_the_page_of_a_shared_one(lab):
    async with lab() as one, lab(shared=True) as two_:
        home, box = peered(one), peered(two_)
        join(home, box)
        entry = home.core.peers.all[box.host]
        home.core.peers.save({box.host: {**entry, "page": "theirs"}})       # not yet ruled anew
        assert home.core.peers.origins() == [f"https://{home.host}"] and home.core.peers.listing() == home.host


@scenario
async def test_what_the_line_brings_counts_only_when_this_pc_decides_so(lab):
    """A shared new PC takes the device, a PC of his alone with "others use it" takes nothing of the line."""
    async with lab() as one, lab(shared=True) as two_, lab() as three:
        home, box, desk = peered(one), peered(two_), peered(three)
        desk.core.config.pc, desk.core.config.host = "desk", "pc-desk.docketrun.in"
        phone = home.phone()
        await home.admin("pin", new_pin="246810")
        await home.core.login.set(USER, PASSWORD)
        await phone.pair()
        line = decoded(invite(home, login=True, device=phone.device))
        assert line["device"]["origin"] == f"https://{home.host}" and line["login"]["host"] == home.host
        text = "vpc1." + b64u(json.dumps(line).encode())
        box.core.invites.start(text, True)
        assert box.core.devices.all[phone.device]["control"] is True
        assert box.core.login.data["trusts"]["host"] == home.host
        assert any("can now control girni. It came with the invitation from mercy." in said for said in box.said)
        desk.core.invites.start(text, True)
        assert desk.core.devices.all == {} and not desk.core.login.data.get("trusts") and not desk.said
        box.core.peers.forget(home.host, "test")                                 # and goes again with the entry
        assert box.core.devices.all == {} and not box.core.login.data.get("trusts")


@scenario
async def test_a_login_in_the_line_that_is_undone_leaves_nothing(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        await home.admin("pin", new_pin="246810")
        await home.core.login.set(USER, PASSWORD)
        new.core.invites.start(invite(home, login=True), False)
        assert new.core.login.data["trusts"]["host"] == home.host
        new.pass_time(86401)
        new.core.invites.pending()
        assert not new.core.login.data.get("trusts") and new.core.peers.all == {}


@scenario
async def test_an_undone_login_leaves_the_trust_of_before_as_it_was(lab):
    """Its round says which passes still count: what he has revoked must not count again."""
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        await home.admin("pin", new_pin="246810")
        await home.core.login.set(USER, PASSWORD)
        was = {"host": "pc-old.docketrun.in", "key": b64u(new.core.key.public), "round": 3}     # any good key
        new.core.login.write(trusts=was)
        new.core.invites.start(invite(home, login=True), False)
        assert new.core.login.data["trusts"]["host"] == home.host
        new.pass_time(86401)
        new.core.invites.pending()
        assert new.core.login.data["trusts"] == was


@scenario
async def test_the_login_pc_gives_passes_for_the_new_one_only_when_ticked(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        await home.admin("pin", new_pin="246810")
        await home.core.login.set(USER, PASSWORD)
        assert join(home, new, line=invite(home, login=True))["peer"]
        assert home.core.login.data["shows"] == {new.host: b64u(new.core.key.public)}


@scenario
async def test_a_new_invitation_is_made_only_on_the_page_that_lists_all(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        join(home, new)
        error = await says(lambda: new.core.invites.make(False, False, None))
        assert error.msg == "Make the invitation on the page of mercy: that one lists all your PCs."
        assert home.core.invites.make(False, False, None)["line"].startswith("vpc1.")


@scenario
async def test_another_address_takes_the_place_of_the_old_entry_only_with_proof(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        join(home, new)
        old_host = new.host
        new.core.config.host = new.host = "pc-moved.docketrun.in"
        line = invite(home)
        new.core.invites.start(line, False)
        begun = new.core.invites.join_begin()["message"]
        assert json.loads(begun["card"])["old"]["host"] == old_host
        said = home.core.invites.join(begun, "")["message"]
        assert said["t"] == "join_ok", said
        assert set(home.core.peers.all) == {new.host}
        assert new.core.invites.join_end(said)["peer"]


@scenario
async def test_the_ops_answer_as_the_agent_asks(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        new.core.invites.start(invite(home), False)
        begun = module.OPS["peer_join_begin"][0](new.core)
        said = module.OPS["peer_join"][0](home.core, message=begun["message"], addr="")
        assert module.OPS["peer_join_end"][0](new.core, message=said["message"])["peer"]["host"] == home.host
        state = module.OPS["peer_state"][0](home.core)
        assert state["invite"] is None and state["joining"] is None
        assert set(state["peers"][new.host]) == {"since", "heard", "claims_alone", "others", "build"}
        assert module.ROOT["join"][1] == {"line": "str(16384)", "others_use_it": "bool"}
        assert module.ADMIN == {}
