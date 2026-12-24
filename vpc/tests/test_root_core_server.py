"""The socket: who may speak, lines that are no requests, events and their order."""

import json
import os
import stat

from vpc.common import registry
from vpc.root import server
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire  # noqa: F401


@scenario
async def test_the_answers_have_the_form_of_the_contract(lab):
    async with lab() as it, Wire(it) as wire:
        assert await wire.ask("hello") == {"id": 1, "ok": True, "data": await it.op("hello")}
        hello = await it.op("hello")
        assert set(hello) == {"pc", "root_pub", "pin_set", "off", "switches", "registry_sha"}
        assert hello["switches"]["idle_minutes"] == 15 and len(hello["registry_sha"]) == 64
        assert await wire.ask("nothing") == {
            "id": 2,
            "ok": False,
            "code": "unknown_action",
            "extra": {},
            "msg": "vpc-root does not know that.",
        }
        assert (await wire.ask("auth", nonce=5))["code"] == "bad_args"
        assert (await wire.ask("read", what="the news"))["code"] == "not_supported"


@scenario
async def test_the_socket_is_for_its_user_and_root_only(lab, monkeypatch):
    async with lab() as it:
        mode = os.stat(it.settings["root_socket"]).st_mode
        assert stat.S_ISSOCK(mode) and stat.S_IMODE(mode) == 0o600  # as root: 0660, root and the user's group
        it.config = it.core.config
        for uid, test, known, root in (
            (0, False, 1, True),
            (1000, False, 1000, False),
            (1001, False, 1000, None),
            (os.geteuid(), True, 1000, True),
            (os.geteuid(), False, 5, None),
        ):
            it.config.uid, it.config.test = known, test

            class Peer:
                def get_extra_info(self, _, uid=uid):
                    return self

                def getsockopt(self, *_, uid=uid):
                    return __import__("struct").pack("3i", 1, uid, 1)

            assert it.server._who(Peer()) is root
        it.config.test = True


@scenario
async def test_a_stranger_is_cut_without_an_answer(lab, monkeypatch):
    async with lab() as it:
        monkeypatch.setattr(it.server, "_who", lambda writer: None)
        async with Wire(it) as wire:
            assert await wire.reader.read() == b""


@scenario
async def test_what_lets_somebody_in_comes_from_root_only(lab):
    async with lab() as it:
        for cmd, more in (("pair", {}), ("pin", {"new_pin": "better-1"}), ("on", {}), ("log", {})):
            await refused(it.admin(cmd, root=False, **more), "refused")
        for cmd in ("status", "devices", "lock_all", "close_door", "off", "remove_browsers"):
            await it.admin(cmd, root=False)
        await refused(it.admin("remove", root=False, device="0" * 16), "not_found")
        await refused(it.admin("format"), "unknown_action")
        await refused(it.op("admin", cmd=["pair"]), "unknown_action")
        assert set(await it.admin("log")) == {"rows", "more"}
        assert (await it.admin("log", verify=True))["ok"] is True


@scenario
async def test_lines_that_are_no_requests_do_not_end_the_connection(lab):
    async with lab() as it, Wire(it) as wire:
        for line in (
            b"",
            b"{",
            b"[]",
            b"5",
            b"\xff\xfe",
            b"[" * 100_000,
            b'{"id": {"a": 1}, "op": "hello"}',
            b'{"op": 5}',
            b'{"id": 1, "op": "admin"}',
            b'{"id": 1, "op": "admin", "cmd": null}',
        ):
            wire.writer.write(line + b"\n")
            assert (await wire.line())["id"] in (None, 1)
        assert (await wire.ask("hello"))["ok"]


@scenario
async def test_a_line_without_an_end_is_not_kept(lab):
    async with lab() as it, Wire(it) as wire:
        block = b"x" * (1 << 20)
        wire.writer.write(b'{"id": 77, "op": "act", "body": "')
        for _ in range(12):
            wire.writer.write(block)
            await wire.writer.drain()
        wire.writer.write(b'"}\n')
        answer = await wire.line()
        assert (answer["id"], answer["code"]) == (77, "bad_args")
        assert (await wire.ask("hello"))["ok"]
        big = await wire.ask("act", sid="x", body="y" * (4 << 20), sig="", opened_at=0)
        assert big["code"] == "locked"  # four MiB are read


@scenario
async def test_a_new_events_connection_first_hears_what_holds_already(lab):
    async with lab() as it:
        phone = await it.ready()

        async def verb(rctx, args, secret):
            async def apply():
                pass

            return {"change": await rctx.guard("rev", "DNS", 60, (), apply=apply)}

        it.core.areas.verbs["net.dns.set"] = verb
        change = (await phone.act("net.dns.set", {"uuid": "u", "auto": True}))["change"]
        job = await it.core.context(None, "pkg.apt.refresh").job("Refresh", ["apt-get", "update"])
        await it.admin("off")
        it.core.emit = it.server.emit
        async with Wire(it) as wire:
            assert await wire.ask("events") == {"id": 1, "ok": True, "data": True}
            first, second, third = [await wire.line() for _ in range(3)]
            assert (first["event"], first["id"], first["kind"]) == ("change", change["id"], "rev")
            assert (second["event"], second["id"], second["kind"]) == ("job", job["id"], "pkg.apt.refresh")
            assert third == {"event": "off"}
            await it.admin("on")
            assert await wire.line() == {"event": "on"}


@scenario
async def test_the_answer_to_off_leaves_before_the_event(lab):
    async with lab() as it:
        phone = await it.ready()
        it.core.emit = it.server.emit
        async with Wire(it) as wire:
            await wire.ask("events")
            await phone.auth()
            wire.events.clear()
            assert (await wire.ask("act", **phone.signed("vpc.off")))["ok"]
            assert [e["event"] for e in wire.events] == ["lock_all"]
            assert await wire.line() == {"event": "off"}


@scenario
async def test_when_the_agent_goes_every_session_ends_and_no_unlock(lab):
    async with lab() as it:
        async with Wire(it) as wire:
            await wire.ask("events")
            phone = await it.ready()
            assert (await wire.ask("check", sid=phone.sid))["data"]["unlocked"]
        await it.settle(lambda: not it.core.sessions.of_device(phone.device))
        assert (await phone.auth())["unlocked_until"]
        async with Wire(it) as wire:
            await wire.ask("events")  # an agent that was started again
            assert (await wire.ask("check", sid=phone.sid))["code"] == "locked"


@scenario
async def test_requests_of_one_connection_begin_in_their_order(lab):
    """Ten signed actions in one go: were they mixed up, the later ones would be refused."""
    async with lab() as it:
        phone = await it.ready()
        sent = [phone.signed("vpc.audit", {"limit": 1}) for _ in range(40)]
        async with Wire(it) as wire:
            wire.writer.write(
                b"".join(json.dumps({"id": n, "op": "act", **s}).encode() + b"\n" for n, s in enumerate(sent))
            )
            answers = [await wire.line() for _ in sent]
        assert all(answer["ok"] for answer in answers) and {a["id"] for a in answers} == set(range(40))


def test_the_line_fits_a_body_of_four_mib():
    assert server.LINE > 4 << 20 and registry.load()
