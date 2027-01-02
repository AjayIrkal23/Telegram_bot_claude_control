"""The list itself (contracts 27.4, 27.8): what goes with an entry that he takes off or that says goodbye, what a
card may change, what counts at once and what waits for him, and the keys of the peer link."""
import pytest

from vpc.common.protocol import VpcError, b64u
from vpc.root.auth import peers as module
from vpc.tests.fixtures.rootlab import BOT, browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import PASSWORD, USER
from vpc.tests.test_peer_root_join import says
from vpc.tests.test_peer_root_lab import files, join, peered

GIRNI = "pc-girni.docketrun.in"
NONCES = (b64u(bytes(range(32))), b64u(bytes(range(32, 64))))


def card(host: str, shared: bool, **more) -> dict:
    return {"name": "girni", "host": host, "system": "linux", "shared": shared, "letter": "X", "shape": "star",
            "bot": None, "others": [], "build": "2026-12-25.1", **more}


async def access(home, peer) -> str:
    """A phone on the page of the peer, a login trusted from it and passes for it. Returns the phone's id."""
    await home.admin("pin", new_pin="246810")
    await home.core.login.set(USER, PASSWORD)
    phone = home.phone()
    await phone.pair()
    home.core.devices.change(phone.device, origin=f"https://{peer.host}")
    home.core.passes.trust(peer.host, b64u(peer.core.key.public), True)
    home.core.passes.show(peer.host, b64u(peer.core.key.public))
    return phone.device


async def pair(lab, one, two, **shared):
    home, new = peered(one), peered(two)
    if not new.core.config.shared:
        new.core.config.pc, new.core.config.host, new.host = "box", "pc-box.docketrun.in", "pc-box.docketrun.in"
    assert join(home, new)["peer"]
    return home, new


@scenario
async def test_forget_takes_everything_that_goes_with_the_entry(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        device = await access(home, new)
        home.events.clear()
        home.core.peers.forget("girni", "taken off")                # a name or a host
        assert home.core.peers.all == {} and files(home, "pcs.json")["peers"] == []
        assert device not in home.core.devices.all
        assert not home.core.login.data.get("trusts") and new.host not in home.core.login.data.get("shows", {})
        assert home.events[0] == {"event": "forget", "name": "girni", "host": new.host}
        assert home.events[-1] == {"event": "pcs"}
        assert [(e["name"], e["why"]) for e in (line["detail"] for line in home.audit("pc_leave"))] == [
            ("girni", "taken off")]
        assert not any("removed at that PC" in said for said in home.said)


@scenario
async def test_forget_of_a_pc_that_is_no_peer_only_tells_the_bot(lab):
    async with lab() as one:
        home = peered(one)
        module.ADMIN["forget"][0](home.core, name="old-laptop")
        assert home.events == [{"event": "forget", "name": "old-laptop", "host": "old-laptop"}]
        assert not (home.folder / "pcs.json").exists()


@scenario
async def test_gone_and_kept_stays_with_everything_but_is_away(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        device = await access(home, new)
        module.OPS["peer_gone"][0](home.core, host=new.host, keep=True)
        assert home.core.peers.all[new.host]["away"] is True
        assert files(home, "pcs.json")["peers"][0]["away"] is True
        assert device in home.core.devices.all and home.core.login.data["trusts"]["host"] == new.host
        assert home.audit("pc_leave")[-1]["detail"]["why"] == "not installed"
        home.core.peers.card(new.host, card(new.host, True))            # it is back
        assert home.core.peers.all[new.host]["away"] is False and "away" not in files(home, "pcs.json")["peers"][0]


@scenario
async def test_gone_for_good_goes_with_everything_and_says_so_quietly(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        device = await access(home, new)
        home.events.clear()
        home.core.peers.gone(new.host, False)
        assert home.core.peers.all == {} and device not in home.core.devices.all
        assert "girni was removed at that PC." in home.said
        assert not [e for e in home.events if e["event"] == "forget"]   # its line on the bot's list is its own
        home.core.peers.gone(new.host, False)                           # a second goodbye changes nothing
        assert home.said.count("girni was removed at that PC.") == 1


@scenario
async def test_stricter_counts_at_once(lab):
    async with lab() as one, lab() as two:
        home, new = await pair(lab, one, two)
        device = await access(home, new)
        assert home.core.peers.all[new.host]["shared"] is False
        home.core.peers.card(new.host, card(new.host, True, name="box"))
        entry = home.core.peers.all[new.host]
        assert (entry["shared"], entry["shape"], entry["page"]) == (True, "square", "mine")
        assert home.core.peers.origins() == [f"https://{home.host}"]
        assert device not in home.core.devices.all
        assert not home.core.login.data.get("trusts") and new.host not in home.core.login.data.get("shows", {})


@scenario
async def test_stricter_that_broke_off_is_finished_with_the_next_card(lab, monkeypatch):
    async with lab() as one, lab() as two:
        home, new = await pair(lab, one, two)
        device = await access(home, new)
        real = home.core.passes.trust

        def full_disk(*args):
            monkeypatch.setattr(home.core.passes, "trust", real)
            raise VpcError("failed", "The disk is full.")
        monkeypatch.setattr(home.core.passes, "trust", full_disk)
        with pytest.raises(VpcError):
            home.core.peers.card(new.host, card(new.host, True))
        home.core.peers.card(new.host, card(new.host, True))
        assert home.core.peers.all[new.host]["shared"] is True
        assert device not in home.core.devices.all and not home.core.login.data.get("trusts")


@scenario
async def test_looser_waits_for_him_and_a_no_is_not_asked_again(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        assert home.core.peers.alone_with_mine() is None
        home.core.peers.card(new.host, card(new.host, False))
        entry = home.core.peers.all[new.host]
        assert entry["shared"] is True and entry["claims_alone"] == "asked"
        home.core.peers.alone(new.host, False)
        assert home.core.peers.all[new.host]["claims_alone"] == "refused"
        home.core.peers.card(new.host, card(new.host, False))       # the same word again
        assert home.core.peers.all[new.host]["claims_alone"] == "refused"
        assert (await says(lambda: home.core.peers.alone(new.host, True))).code == "refused"
        home.core.peers.card(new.host, card(new.host, True))         # its word changes, and may change again
        home.core.peers.card(new.host, card(new.host, False))
        home.core.peers.alone(new.host, True)
        entry = home.core.peers.all[new.host]
        assert (entry["shared"], entry["claims_alone"], entry["shape"]) == (False, None, "circle")
        assert home.core.peers.alone_with_mine() == "girni"


@scenario
async def test_a_card_changes_only_what_it_may(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        peers = home.core.peers
        other = {"name": "lab", "host": "pc-lab.docketrun.in", "system": "linux", "shared": True, "bot_id": 7}
        peers.card(new.host, card(new.host, True, name="workbench", bot={"id": 99, "username": "x", "state": "ok"},
                                  wake="AA:BB:CC:DD:EE:FF", others=[other, {"name": "bad name"}]))
        entry = peers.all[new.host]
        assert (entry["name"], entry["letter"], entry["bot_id"], entry["wake"]) == ("workbench", "W", 99,
                                                                                    "aa:bb:cc:dd:ee:ff")
        assert entry["others"] == [] and peers.bot_ids() == {99}        # it does not list this PC: no others
        peers.card(new.host, card(new.host, True, name="workbench"))    # an empty bot never replaces one
        assert peers.all[new.host]["bot_id"] == 99
        error = await says(lambda: peers.card(new.host, card(new.host, True, name="mercy")))
        assert error.msg == "Another of your PCs is called mercy."
        assert (await says(lambda: peers.card(new.host, card("pc-evil.docketrun.in", True)))).code == "bad_args"
        assert (await says(lambda: peers.card("pc-evil.docketrun.in", {}))).code == "not_found"
        peers.renamed(new.host, "bench")
        assert peers.all[new.host]["name"] == "bench"
        assert (await says(lambda: peers.renamed(new.host, "mercy"))).code == "refused"
        # from the other side the page of mercy is accepted, so mercy's others count there
        new.core.peers.card(home.host, {**card(home.host, False, name="mercy"), "others": [other]})
        assert new.core.peers.others() == [other] and new.core.peers.bot_ids() == {BOT, 7}
        assert files(new, "pcs.json")["others"] == [other]


@scenario
async def test_an_unchanged_card_writes_at_most_once_an_hour(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        home.core.peers.card(new.host, card(new.host, True))
        first = home.core.peers.all[new.host]["heard"]
        home.pass_time(60)
        home.events.clear()
        home.core.peers.card(new.host, card(new.host, True, build="2026-12-26.1"))
        assert home.core.peers.all[new.host]["heard"] == first and not home.events
        home.pass_time(3600)
        home.core.peers.card(new.host, card(new.host, True, build="2026-12-26.1"))
        assert home.core.peers.all[new.host]["heard"] >= first + 3600
        assert home.core.peers.all[new.host]["build"] == "2026-12-26.1" and not home.events


@scenario
async def test_both_ends_derive_the_same_keys_and_only_for_a_peer(lab):
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        server = module.OPS["peer_key"][0](home.core, host=new.host, client_nonce=NONCES[0],
                                           server_nonce=NONCES[1], client=False)
        client = new.core.peers.key(home.host, *NONCES, True)
        assert client["out"] == server["in"] and client["in"] == server["out"] and client["out"] != client["in"]
        again = new.core.peers.key(home.host, NONCES[1], NONCES[0], True)
        assert again["out"] != client["out"]                        # other nonces, other keys
        assert (await says(lambda: home.core.peers.key("pc-evil.docketrun.in", *NONCES, True))).code == "not_found"


@scenario
async def test_leave_tells_the_agent_and_empties_the_lists_only_with_purge(lab, monkeypatch):
    monkeypatch.setattr(module, "LEAVE_WAIT", 0)
    async with lab() as one, lab(shared=True) as two:
        home, new = await pair(lab, one, two)
        home.events.clear()
        assert await module.ROOT["leave"][0](home.core, purge=False) is True
        assert home.events == [{"event": "leave", "purge": False}] and new.host in home.core.peers.all
        assert await module.ROOT["leave"][0](home.core, purge=True) is True
        assert home.core.peers.all == {} and files(home, "pcs.json")["peers"] == []


@scenario
async def test_a_broken_list_is_set_aside(lab):
    async with lab() as one:
        path = one.folder / "state" / "peers.json"
        path.write_text("{not json")
        home = peered(one)
        assert home.core.peers.all == {} and "peers" in home.core.store.broken
        assert path.with_name("peers.json.broken").exists()


@scenario
async def test_each_start_writes_the_files_of_the_list_again(lab):
    async with lab() as one, lab(shared=True) as two_:
        home, new = peered(one), peered(two_)
        join(home, new)
        (home.folder / "pcs.json").write_text("{}")      # a write that was cut off behind peers.json
        await home.again()
        assert [row["host"] for row in files(home, "pcs.json")["peers"]] == [new.host]
        written = (home.folder / "pcs.json").read_text()
        (home.folder / "state" / "peers.json").write_text("{not json")
        await home.again()                                # what cannot be read is no empty list
        assert (home.folder / "pcs.json").read_text() == written


def test_the_tables_of_ops():
    assert set(module.OPS) == {"peer_key", "peer_card", "peer_gone"}
    assert set(module.ADMIN) == {"forget"} and set(module.ROOT) == {"leave"}
