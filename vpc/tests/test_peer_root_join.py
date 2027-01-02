"""Joining between two vpc-roots (contracts 27.3, 27.5): the invitation, the two messages, what is kept, what a
refusal undoes, and that a refused line learns nothing."""
import hmac
import json
import stat

from vpc.common.protocol import VpcError, b64u, lp, unb64u
from vpc.root.auth.invitation import WRONG
from vpc.tests.fixtures.rootlab import BOT, TOKEN, browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.test_peer_root_lab import SERVER, answer, files, invite, join, peered


def two(lab):
    """mercy, his alone, and girni, shared."""
    return lab(), lab(shared=True)


def decoded(line: str) -> dict:
    return json.loads(unb64u(line.removeprefix("vpc1.")))


def mac(k: bytes, *parts) -> str:
    return b64u(hmac.new(k, lp(*parts), "sha256").digest())


async def says(work) -> VpcError:
    """A call that is not async and has to be refused."""
    try:
        work()
    except VpcError as error:
        return error
    raise AssertionError("it was allowed")


@scenario
async def test_the_line_holds_what_the_contract_says_and_the_code_is_not_kept(lab):
    async with lab() as one:
        home = peered(one)
        made = home.core.invites.make(True, False, None)
        line = decoded(made["line"])
        assert line["v"] == 1 and line["domain"] == "docketrun.in" and line["join"] == SERVER["join"]
        assert line["front"] == {"addr": SERVER["addr"], "cert_sha256": SERVER["cert_sha256"]}
        assert line["until"] == made["until"] and 86390 < line["until"] - home.core.clock.wall() <= 86400
        assert line["from"] == {"name": "mercy", "host": home.host, "root_pub": b64u(home.core.key.public),
                                "shared": False, "bot_id": BOT}
        assert line["names"] == ["mercy"] and line["bot"] == TOKEN
        assert "device" not in line and "login" not in line
        kept = home.core.store.state["invite"]
        assert set(kept) == {"k", "until", "login", "wrong", "used", "bot"}
        assert line["code"] not in (home.folder / "state" / "state.json").read_text()
        assert home.core.invites.pending()["invite"] == {"until": made["until"]}
        assert TOKEN not in str(home.audit()) and [e["ev"] for e in home.audit("invite")] == ["invite"]
        assert "bot" not in decoded(invite(home))


@scenario
async def test_two_pcs_join_and_both_keep_each_other(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        done = join(home, new)
        assert done == {"peer": {"name": "mercy", "host": home.host}}
        entry = home.core.peers.all[new.host]
        assert (entry["name"], entry["shared"], entry["shape"], entry["letter"]) == ("girni", True, "square", "G")
        assert entry["root_pub"] == b64u(new.core.key.public) and entry["bot_id"] == BOT
        for it, name in ((home, "pcs.json"), (home, "page.json"), (home, "manifest.webmanifest"), (new, "pcs.json")):
            assert stat.S_IMODE((it.folder / name).stat().st_mode) == 0o644
        assert stat.S_IMODE((home.folder / "state" / "peers.json").stat().st_mode) == 0o600
        assert files(home, "pcs.json")["peers"] == [{
            "host": new.host, "root_pub": entry["root_pub"], "name": "girni", "system": "linux", "shared": True,
            "bot_id": BOT, "page": "mine"}]
        assert files(home, "manifest.webmanifest")["name"] == "Docketrun Assist"
        assert files(new, "manifest.webmanifest")["name"] == "Docketrun Assist girni"
        assert "girni is one of your PCs now." in home.said
        assert [e["ev"] for e in home.audit("pc_join")] == ["pc_join"]
        assert not (new.folder / "state" / "joining.json").exists()
        assert new.core.invites.pending() == {"invite": None, "joining": None}
        assert home.core.invites.pending()["invite"] is None            # used
        assert {"event": "join", "host": home.host} in new.events
        assert {"event": "pcs"} in home.events and {"event": "pcs"} in new.events


@scenario
async def test_the_same_card_gets_the_same_answer_again_and_another_finds_it_used(lab):
    first, second = two(lab)
    async with first as one, second as two_, lab(shared=True) as three:
        home, new, late = peered(one), peered(two_), peered(three)
        late.core.config.pc, late.core.config.host = "lab", "pc-lab.docketrun.in"
        line = invite(home)
        new.core.invites.start(line, False)
        message = new.core.invites.join_begin()["message"]
        said = home.core.invites.join(message, "")["message"]
        assert said["t"] == "join_ok"
        assert home.core.invites.join(message, "")["message"] == said          # the answer was lost on the way
        late.core.invites.start(line, False)
        refusal = answer(home, late)
        assert refusal["t"] == "join_no" and refusal["code"] == "void" and refusal["mac"]
        assert late.core.invites.join_end(refusal) == {"peer": None}
        assert late.core.peers.all == {} and "not valid any more" in late.core.invites.pending()["joining"]["error"]
        invite(home)                                                           # a new one: the used one is void
        assert home.core.invites.join(message, "")["message"] == said
        home.core.peers.forget("girni", "test")
        assert home.core.invites.join(message, "")["message"]["code"] == "void"


@scenario
async def test_an_unknown_code_learns_nothing_and_five_wrong_macs_end_it(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        new.core.invites.start(invite(home), False)
        message = new.core.invites.join_begin()["message"]
        unknown = home.core.invites.join({**message, "id": "0" * 8}, "")["message"]
        assert unknown == {"t": "join_no", "code": "not_found", "msg": "This PC does not know that invitation."}
        assert home.core.store.state["invite"]["wrong"] == 0
        for wrong in range(1, 6):
            said = home.core.invites.join({**message, "mac": b64u(bytes(32))}, "")["message"]
            assert said == unknown and not home.core.peers.all, wrong
        assert home.core.store.state["invite"] == {}
        refusal = home.core.invites.join(message, "")["message"]
        assert refusal["code"] == "void" and refusal["mac"]
        assert new.core.invites.join_end(unknown) == {"peer": None}            # it goes on trying
        assert "does not know this invitation" in new.core.invites.pending()["joining"]["error"]
        assert home.host in new.core.peers.all


@scenario
async def test_a_refusal_that_is_signed_undoes_the_joining_and_says_why(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        new.core.config.pc = "mercy2"
        home.core.peers.add({"host": "pc-x.docketrun.in", "name": "mercy2", "system": "linux", "shared": True,
                             "root_pub": b64u(home.core.key.public)}, "mine")
        new.core.invites.start(invite(home), False)
        said = answer(home, new)
        assert said["msg"] == ("Another of your PCs is called mercy2. If it is the same PC after a new setup, take the old "
                               "one off the list first; otherwise give this PC another name.")
        new.core.invites.join_end(said)
        assert new.core.peers.all == {}
        assert new.core.invites.pending()["joining"]["error"] == (
            "mercy said no: another of your PCs is called mercy2. If it is the same PC after a new setup, take the old one "
            "off the list first; otherwise give this PC another name: sudo vpc setup --change name. Then join with a new "
            "invitation: sudo vpc setup --change join.")
        assert files(new, "pcs.json")["peers"] == [] and new.events[-1] == {"event": "pcs"}


@scenario
async def test_an_answer_with_a_changed_word_is_not_taken(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        new.core.invites.start(invite(home), False)
        said = answer(home, new)
        card = json.loads(said["card"])
        for changed in ({**said, "mac": b64u(bytes(32))},
                        {**said, "card": json.dumps({**card, "shared": True})},
                        {"t": "join_no", "code": "void", "msg": "no", "mac": b64u(bytes(32))}, {"t": "hello"}):
            assert (await says(lambda: new.core.invites.join_end(changed))).code == "bad_args", changed
        assert new.core.invites.join_end(said)["peer"]["name"] == "mercy"


@scenario
async def test_time_ends_an_invitation_and_a_joining_and_a_restart_keeps_the_reason(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        line = invite(home)
        new.core.invites.start(line, False)
        for it in (home, new):
            it.pass_time(86401)
        assert home.core.invites.pending()["invite"] is None
        said = home.core.invites.join({"t": "join", "id": "12345678", "card": "{}", "mac": "x"}, "")["message"]
        assert "mac" not in said
        ended = new.core.invites.pending()["joining"]["error"]
        assert "ran out" in ended and new.core.peers.all == {}
        await new.again()
        peered(new)
        assert new.core.invites.pending()["joining"]["error"] == ended
        assert (await says(lambda: new.core.invites.start(line, False))).code == "refused"


@scenario
async def test_a_line_that_is_none_is_refused(lab):
    async with lab(shared=True) as two_:
        new = peered(two_)
        for line in ("", "vpc1.", "vpc1.e30", "vpc2.e30", "vpc1." + b64u(b'{"v":1,"from":{}}'), "x" * 17000):
            assert (await says(lambda: new.core.invites.start(line, False))).code == "bad_args", line[:40]
        assert new.core.peers.all == {} and not new.events


@scenario
async def test_a_line_whose_end_was_put_off_is_refused_like_any_altered_one(lab):
    """A true one ends after a day; one more day is left for clocks that differ."""
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        line, now = decoded(invite(home)), int(new.core.clock.wall())

        def start(after: int) -> None:
            new.core.invites.start("vpc1." + b64u(json.dumps({**line, "until": now + after}).encode()), False)
        for after in (2 * 86400 + 60, 2**39):
            error = await says(lambda: start(after))
            assert (error.code, error.msg) == ("bad_args", WRONG), after
        assert new.core.peers.all == {} and not new.events
        start(2 * 86400 - 60)
        assert list(new.core.peers.all) == [home.host]


@scenario
async def test_a_card_that_is_junk_gets_no_entry(lab):
    first, second = two(lab)
    async with first as one, second as two_:
        home, new = peered(one), peered(two_)
        new.core.invites.start(invite(home), False)
        good = new.core.invites.join_begin()["message"]
        card = json.loads(good["card"])
        k = unb64u(new.core.invites._joining()["k"])
        for junk in ({"name": "a b"}, {"name": "all"}, {"host": "pc-evil.example.com"}, {"host": "pc girni"},
                     {"root_pub": b64u(bytes(65))}, {"shared": "yes"}, {"system": "plan9"}):
            text = json.dumps({**card, **junk})
            signed = mac(k, "vpc1 join", home.host, text)
            said = home.core.invites.join({**good, "card": text, "mac": signed}, "")["message"]
            assert said["t"] == "join_no" and said["code"] == "refused", junk
        assert home.core.peers.all == {} and home.core.store.state["invite"]["wrong"] == 0
        assert home.core.invites.join(good, "")["message"]["t"] == "join_ok"
