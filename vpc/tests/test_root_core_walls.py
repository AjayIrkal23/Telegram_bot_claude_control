"""Limits and closed doors of the root core that no other test held: each of these fails when its rule is taken out."""

import asyncio
import errno
import json
import stat

import pytest

from vpc.root import audit as audit_module
from vpc.root import server, store, tickets
from vpc.root.audit import Audit
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire, clock  # noqa: F401

# the log


@pytest.fixture
def log(tmp_path, clock):
    return Audit(tmp_path / "log", "mercy", clock)


def lines(log) -> list[dict]:
    return [json.loads(line) for path in log._files() for line in path.read_bytes().splitlines()]


def test_a_secret_in_what_an_event_says_is_hidden_too(log):
    """Not only arguments: the name of a change or the text of an error may quote a command."""
    log.write("change_reverted", {"what": "The proxy http://me:GEHEIM@proxy:3128", "msg": "curl -u me:GEHEIM failed"})
    assert b"GEHEIM" not in log._files()[0].read_bytes()
    assert lines(log)[0]["detail"]["what"].startswith("The proxy")


def test_a_number_that_is_left_out_shows_although_the_chain_fits(log):
    log.write("start")
    line = {"seq": 3, "ts": 1, "pc": "mercy", "device": None, "ev": "on", "detail": {}, "prev": log.prev}
    raw = json.dumps(line, separators=(",", ":")).encode()
    with open(log._files()[0], "ab") as file:
        file.write(raw + b"\n")
    log.prev = audit_module._hash(raw)
    assert log.verify() == {"ok": False, "lines": 2, "cut": 0, "broken": 3}


def test_a_disk_that_stays_full_does_not_fill_the_memory_and_says_how_much_is_lost(log, monkeypatch):
    log.write("start")
    monkeypatch.setattr(audit_module, "WAITING_MAX", 1000)

    def full(path):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(log, "_open", full)
    for _ in range(50):
        log.write("off")
    assert len(log._waiting) <= 1000
    monkeypatch.undo()
    kept = log.seq
    log.write("on")
    assert lines(log)[-1]["detail"] == {"lost": 50 - (kept - 1)} and lines(log)[-1]["seq"] == kept + 1
    assert log.verify()["ok"]


def test_only_root_and_adm_read_the_log(log):
    log.write("start")
    assert stat.S_IMODE(log._files()[0].stat().st_mode) == 0o640


# the socket


@scenario
async def test_who_does_not_read_its_answers_is_cut(lab, monkeypatch):
    monkeypatch.setattr(server, "UNSENT_MAX", 100_000)
    async with lab() as it:
        monkeypatch.setitem(server.ops.OPS, "hello", (lambda core: "x" * 50_000, {}))
        async with Wire(it) as wire:
            assert (await wire.ask("nonce"))["ok"] and len(it.server._open) == 1
            wire.reader._transport.pause_reading()
            for number in range(200):
                wire.writer.write(json.dumps({"id": number, "op": "hello"}).encode() + b"\n")
            await it.settle(lambda: not it.server._open)
        async with Wire(it) as wire:
            assert (await wire.ask("nonce"))["ok"]


@scenario
async def test_the_agent_cannot_shut_sudo_vpc_out(lab, monkeypatch):
    """With every connection taken by the agent, or by whoever has taken it over, root still turns the PC off."""
    monkeypatch.setattr(server, "CONNECTIONS", 3)
    async with lab() as it:
        root = [False]
        monkeypatch.setattr(it.server, "_who", lambda writer: root[0])
        wires = [Wire(it) for _ in range(4)]
        for wire in wires[:3]:
            await wire.__aenter__()
            assert (await wire.ask("nonce"))["ok"]
        await wires[3].__aenter__()
        assert await asyncio.wait_for(wires[3].reader.read(), 5) == b""
        root[0] = True
        async with Wire(it) as sudo:
            assert (await sudo.ask("admin", cmd="off"))["ok"]
        for wire in wires:
            await wire.__aexit__()


@scenario
async def test_what_breaks_inside_says_nothing_about_it_outside(lab, monkeypatch, capfd):
    """An error of Python may quote a secret or the text of a stranger."""
    async with lab() as it:

        def boom(core):
            raise RuntimeError("GEHEIM")

        monkeypatch.setitem(server.ops.OPS, "hello", (boom, {}))
        async with Wire(it) as wire:
            answer = await wire.ask("hello")
        assert answer == {"id": 1, "ok": False, "code": "failed", "msg": "That did not work.", "extra": {}}
        said = capfd.readouterr().err
        assert "error RuntimeError at" in said and "GEHEIM" not in said


@pytest.mark.parametrize("number", ["1e999", "-1e999", "NaN", "Infinity"])
@scenario
async def test_no_number_gets_into_the_log_that_the_app_cannot_read(lab, number):
    """Python writes it back as Infinity or NaN, which is no JSON: one such line, and the page Activity stays empty."""
    async with lab() as it, Wire(it) as wire:
        detail = '{"act": "files.mkdir", "args": {"path": "/x", "n": %s}}' % number
        wire.writer.write(b'{"id": 1, "op": "log", "ev": "use", "detail": %s}\n' % detail.encode())
        assert (await wire.line())["code"] == "bad_args"
        assert not it.audit("use") and (await wire.ask("nonce"))["ok"]


# root terminals and root files


@scenario
async def test_a_ticket_from_before_lock_everything_opens_nothing_after_the_next_unlock(lab):
    async with lab() as it:
        phone = await it.ready()

        async def term(rctx, args, reader, writer):
            rctx.answer(True)

        it.core.areas.streams["term"] = term
        old = it.core.context(it.core.sessions.get(phone.sid), "x").ticket("term", {})
        await it.admin("lock_all")
        await phone.unlock()
        async with Wire(it) as wire:
            answer = await wire.ask("term_attach", sid=phone.sid, attach=old, cols=80, rows=24)
        assert answer["code"] == "not_found"


@scenario
async def test_a_zip_that_breaks_off_has_no_end():
    sent = []

    class Other:
        def write(self, data):
            sent.append(data)

        async def drain(self):
            pass

    def work(write):
        write(b"half")
        write(b"")  # an empty piece is not the end either
        raise OSError(errno.EIO, "the disk")

    with pytest.raises(OSError):
        await tickets.send_pieces(Other(), work)
    assert sent == [b"\0\0\0\4half"]
    await tickets.send_pieces(Other(), lambda write: None)
    assert sent[1:] == [b"\0\0\0\0"]


# the notes


def test_a_note_that_is_a_link_is_not_followed(tmp_path):
    store.write(tmp_path / "real.json", b"{}")
    (tmp_path / "state.json").symlink_to(tmp_path / "real.json")
    assert store.read(tmp_path / "real.json") == {}
    with pytest.raises(store.Broken):
        store.read(tmp_path / "state.json")
