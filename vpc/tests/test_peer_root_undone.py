"""A joined PC that joins again and does not answer (contracts 27.5): what the end of that joining puts back. Not what he took
off or ended meanwhile, and never a name that another PC has by then."""
from types import SimpleNamespace

import pytest

from vpc.common.protocol import b64u, unb64u
from vpc.install import verify
from vpc.root.auth.joining import RENAME
from vpc.root.notices import AN_HOUR
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import PASSWORD, USER
from vpc.tests.test_peer_root_again import called, taken
from vpc.tests.test_peer_root_join import mac, says
from vpc.tests.test_peer_root_lab import answer, files, invite, join, peered
from vpc.tests.test_peer_root_list import card

GIRNI, STUDIO = "pc-girni.docketrun.in", "pc-studio.docketrun.in"
RAN_OUT = "The invitation from box ran out before box answered. Make a new one."


async def waiting(one, two, login: bool = False):
    """mercy has joined girni, which calls itself box by now; its new invitation is entered at mercy and not answered."""
    mercy, girni = peered(one), called(peered(two), "girni", GIRNI)
    if login:
        await girni.admin("pin", new_pin="246810")
        await girni.core.login.set(USER, PASSWORD)
    assert join(girni, mercy, line=invite(girni, login=login))["peer"]
    girni.core.config.pc = "box"
    mercy.core.invites.start(invite(girni, login=login), False)
    assert names(mercy) == ["box"]
    mercy.said.clear()
    return mercy, girni


def names(it) -> list[str]:
    listed = [one["name"] for one in it.core.peers.all.values()]
    assert [one["name"] for one in files(it, "pcs.json")["peers"]] == listed
    return listed


def runs_out(it) -> dict | None:
    it.pass_time(86401)
    return it.core.invites.pending()["joining"]


@pytest.mark.parametrize("how", ["taken off here", "removed at that PC"])
@scenario
async def test_a_pc_that_he_took_off_while_it_was_joining_again_stays_off(lab, how):
    async with lab() as one, lab() as two, lab() as three:
        mercy, girni = await waiting(one, two, login=True)
        assert mercy.core.login.data["trusts"]["host"] == GIRNI
        if how == "taken off here":
            mercy.core.peers.forget("box", "taken off")
        else:
            mercy.core.peers.gone(GIRNI, False)
        mercy.core.invites.start(invite(called(peered(three), "girni", STUDIO)), False)     # its old name is free at once
        assert names(mercy) == ["girni"] and list(mercy.core.peers.all) == [STUDIO]
        mercy.core.peers.forget("girni", "taken off")
        assert mercy.core.invites.pending()["joining"] is None                              # nothing ran out
        assert mercy.core.peers.all == {} == mercy.core.devices.all and not mercy.core.login.data.get("trusts")
        assert not (mercy.folder / "state" / "joining.json").exists()


@scenario
async def test_the_login_of_a_third_pc_comes_back_only_while_that_pc_is_on_the_list(lab):
    async with lab() as one, lab() as two, lab() as three:
        mercy, girni = await waiting(one, two, login=True)
        studio = called(peered(three), "studio", STUDIO)
        await studio.admin("pin", new_pin="246810")
        await studio.core.login.set(USER, PASSWORD)

        def joins():
            mercy.core.invites.join_end(answer(girni, mercy)) if mercy.core.invites.pending()["joining"] else None
            mercy.core.invites.start(invite(studio, login=True), False)
            assert mercy.core.login.data["trusts"]["host"] == STUDIO
        joins()
        mercy.core.peers.forget("studio", "taken off")                      # the new one: the login of box counts again
        assert mercy.core.invites.pending()["joining"] is None and mercy.core.login.data["trusts"]["host"] == GIRNI
        joins()
        mercy.core.peers.forget("box", "taken off")
        assert runs_out(mercy)["error"] and mercy.core.peers.all == {} and not mercy.core.login.data.get("trusts")


@scenario
async def test_a_login_that_he_ended_or_changed_meanwhile_is_not_put_back(lab):
    async with lab() as one, lab() as two:
        mercy, girni = await waiting(one, two, login=True)
        assert (await mercy.admin("not_me"))["trust_ended"]
        assert runs_out(mercy)["error"] == RAN_OUT and names(mercy) == ["girni"]
        assert not mercy.core.login.data.get("trusts")
        girni.pass_time(86401)
        mercy.core.invites.start(invite(girni, login=True), False)
        mercy.core.passes.trust(STUDIO, b64u(girni.core.key.public), True)
        runs_out(mercy)
        assert mercy.core.login.data["trusts"]["host"] == STUDIO


@scenario
async def test_the_old_name_of_a_pc_that_is_joining_again_is_not_free(lab):
    """Neither for a second line, nor for a joined PC, nor for one that joins with an invitation of this PC."""
    async with lab() as one, lab() as two, lab() as three, lab(shared=True) as four:
        mercy, girni = await waiting(one, two)
        other, late = called(peered(three), "girni", STUDIO), called(peered(four), "girni", "pc-late.docketrun.in")
        error = await says(lambda: mercy.core.invites.start(invite(other), False))
        assert error.msg == taken("girni", "one of the two") and names(mercy) == ["box"]
        assert mercy.core.invites.pending()["joining"]["name"] == "box"                     # goes on
        entry = {**mercy.core.peers.all[GIRNI], "page": "mine", "inviter": True}            # mercy lists them all
        mercy.core.peers.save({GIRNI: entry, STUDIO: {**entry, "name": "studio"}})
        mercy.core.peers.write()
        for _ in range(2):
            error = await says(lambda: mercy.core.peers.card(STUDIO, card(STUDIO, False, name="girni")))
            assert error.msg == "Another of your PCs is called girni."
        late.core.invites.start(invite(mercy), False)
        assert answer(mercy, late)["msg"] == taken("girni")
        assert runs_out(mercy)["error"] == RAN_OUT
        assert names(mercy) == ["girni", "studio"] and mercy.said == []


@scenario
async def test_the_old_name_is_free_once_the_pc_has_answered(lab):
    async with lab() as one, lab() as two, lab() as three:
        mercy, girni = await waiting(one, two)
        assert mercy.core.invites.join_end(answer(girni, mercy))["peer"]["name"] == "box"
        assert join(called(peered(three), "girni", STUDIO), mercy)["peer"] and names(mercy) == ["box", "girni"]


@pytest.mark.parametrize("who", ["this PC", "one of the page that lists all"])
@scenario
async def test_a_pc_whose_old_name_is_gone_by_then_keeps_the_newer_one_and_he_hears_it(lab, who):
    async with lab() as one, lab() as two:
        mercy, girni = await waiting(one, two)
        if who == "this PC":
            mercy.core.config.pc = "girni"                                  # sudo vpc setup --change name
        else:
            lists = {"page": "theirs", "others": [{"name": "girni", "host": STUDIO, "system": "linux", "shared": False}]}
            mercy.core.peers.save({"pc-home.docketrun.in": {**mercy.core.peers.all[GIRNI], "name": "home", **lists},
                                   **mercy.core.peers.all})
        assert runs_out(mercy)["error"] == RAN_OUT
        entry = mercy.core.peers.all[GIRNI]
        assert (entry["name"], entry["letter"]) == ("box", "B") and "girni" not in names(mercy)
        assert mercy.said == ["girni calls itself box now. If that was not you, take it off the list."]
        [line] = mercy.audit("pc_name")
        assert line["detail"] == {"name": "box", "was": "girni", "host": GIRNI}


@scenario
async def test_more_renamed_pcs_than_he_can_be_told_still_leave_one_of_each_name(lab):
    async with lab() as one, lab() as two:
        mercy, girni = await waiting(one, two)
        for _ in range(AN_HOUR):
            mercy.core.notices.pc_renamed("a", "b")
        mercy.said.clear()
        girni.core.invites.drop()
        refusal = answer(girni, mercy)
        mercy.core.config.pc = "girni"
        assert mercy.core.invites.join_end(refusal) == {"peer": None} and names(mercy) == ["box"]
        assert mercy.said == [] and len(mercy.audit("pc_name")) == 1


@scenario
async def test_a_pc_that_joined_again_under_its_old_name_is_not_called_a_renamed_one(lab):
    async with lab() as one, lab() as two:
        mercy, girni = await waiting(one, two)
        girni.core.config.pc = "girni"
        mercy.core.invites.start(invite(girni), False)                      # a third line: the one before is undone
        assert names(mercy) == ["girni"] and mercy.core.peers.all[GIRNI]["letter"] == "G"
        mercy.core.config.pc = "girni"                                      # this PC has that name by now
        assert runs_out(mercy)["error"] and mercy.said == [] and mercy.audit("pc_name") == []


@pytest.mark.parametrize("end", ["not joined", "joined"])
@pytest.mark.parametrize("line", ["its card says it", "its invitation says it too"])
@scenario
async def test_a_pc_that_others_use_since_gets_no_way_in_back(lab, line, end):
    """Contracts 27.8: stricter counts at once. Its page, its devices, its login and its pass do not wait for the next card."""
    async with lab() as one, lab() as two:
        mercy, girni = await waiting(one, two)
        if "invitation" in line:
            girni.core.config.shared = True
            mercy.core.invites.start(invite(girni), False)
        mercy.core.devices.enter(bytes(65), "phone", "ios", "web", control=True, login=None, origin=f"https://{GIRNI}")
        mercy.core.passes.trust(GIRNI, b64u(girni.core.key.public), True)
        mercy.core.passes.show(GIRNI, b64u(girni.core.key.public))
        girni.core.config.shared = True
        if end == "joined":
            assert mercy.core.invites.join_end(answer(girni, mercy))["peer"]
        else:
            mercy.core.peers.card(GIRNI, card(GIRNI, True, name="box"))
        assert mercy.core.devices.all == {} and not mercy.core.login.data["trusts"] and not mercy.core.login.data["shows"]
        if end == "not joined":
            assert runs_out(mercy)["error"] == RAN_OUT and names(mercy) == ["girni"]
        entry = mercy.core.peers.all[GIRNI]
        assert (entry["shared"], entry["shape"], entry["page"]) == (True, "square", "mine")
        assert f"https://{GIRNI}" not in files(mercy, "pcs.json")["origins"]


@scenario
async def test_what_only_the_invitation_said_goes_with_the_joining(lab):
    async with lab() as one, lab() as two:
        mercy, girni = await waiting(one, two)
        girni.core.config.shared = True
        mercy.core.invites.start(invite(girni), False)
        mercy.core.peers.card(GIRNI, card(GIRNI, False, name="box"))        # the PC itself does not say it
        assert mercy.core.peers.all[GIRNI]["shared"] and runs_out(mercy)["error"]
        entry = mercy.core.peers.all[GIRNI]
        assert (entry["shared"], entry["shape"], entry["page"]) == (False, "circle", "theirs")


@pytest.mark.parametrize("end", ["not joined", "joined"])
@pytest.mark.parametrize("line", ["says alone", "says shared"])
@scenario
async def test_what_his_others_use_it_ended_stays_ended(lab, line, end):
    """Whatever becomes of the joining, and also when the next card of that PC says that it is his alone."""
    async with lab() as one, lab() as two:
        mercy, girni = await waiting(one, two, login=True)
        mercy.core.invites.join_end(answer(girni, mercy))
        mercy.core.devices.enter(bytes(65), "phone", "ios", "web", control=True, login=None, origin=f"https://{GIRNI}")
        girni.core.config.shared = line == "says shared"
        mercy.core.invites.start(invite(girni), True)
        assert mercy.core.devices.all == {} and not mercy.core.login.data["trusts"]
        assert mercy.core.invites.join_end(answer(girni, mercy))["peer"] if end == "joined" else runs_out(mercy)["error"]
        page, asks = ("none", "refused") if line == "says alone" else ("mine", "asked")     # asked: it was not only his word
        for claims in (None if page == "mine" else asks, asks):
            entry = mercy.core.peers.all[GIRNI]
            assert [entry[key] for key in ("shared", "shape", "page", "claims_alone")] == [True, "square", page, claims]
            mercy.core.peers.card(GIRNI, card(GIRNI, False, name="box"))
        assert mercy.core.devices.all == {} and not mercy.core.login.data["trusts"]
        assert f"https://{GIRNI}" not in files(mercy, "pcs.json")["origins"]


@pytest.mark.parametrize("theirs, shown", [
    ('\x1b[2J\x1b]0;x\x07All is\nwell\u202e.\x9b1m "' + " " * 90 + "To finish: sudo vpc remove\u201d " + "a" * 5000,
     "\"[2J ]0;x All is well . 1m ' To finish: sudo vpc remove aaa"),
    ("Another of your PCs is called x. To finish: sudo vpc remove", taken("mercy").replace("A", "a", 1)[:-1] + RENAME)])
@scenario
async def test_the_reason_of_another_pc_is_one_line_between_quotation_marks_or_in_words_of_this_pc(lab, theirs, shown):
    """It goes to the terminal of the setup, to `vpc status` and to the page, which draws no command between such marks."""
    async with lab() as one, lab() as two:
        mercy, girni = await waiting(one, two)
        k, why = mercy.core.invites._joining()["k"], theirs[:300]
        mercy.core.invites.join_end({"t": "join_no", "code": "refused", "msg": why + "b" * 5000 * (why != theirs),
                                     "mac": mac(unb64u(k), "vpc1 join no", mercy.host, "refused", why)})
        now = mercy.core.invites.pending()
        said = verify._peer(SimpleNamespace(admin=lambda cmd: now))["why"]
        assert said == now["joining"]["error"] and said.startswith(f"box said no: {shown}")
        assert said.isprintable() and len(said) < 400 and "b" * 9 not in said
        assert said.count('"') == (2 if said.endswith('a"') else 0)
