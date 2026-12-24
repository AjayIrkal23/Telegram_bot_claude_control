"""The places before the login: strangers cannot take the last ones from the addresses that he comes from."""
import asyncio
import errno
import json
import stat
from pathlib import Path

import aiohttp
import pytest
from test_agent_core_rootchanges import DOOR
from test_agent_core_world import World, eventually, in_world

from vpc.agent import known

HOME = "203.0.113.9:5000"               # where w.browser() comes from
DAY = 86400


def on_disk(w) -> dict:
    """{} when there is no file, which is how it is once nobody is left."""
    file = Path(w.dir, "known.json")
    return json.loads(file.read_text()) if file.exists() else {}


async def crowd(w, sockets: int = 192) -> None:
    """Strangers with many addresses, eight sockets from each."""
    for n in range(sockets):
        await w.socket(addr=f"198.51.{n // 8}.1:{n}")


async def let_in(w, addr: str) -> bool:
    try:
        ws = await w.socket(addr=addr)
    except aiohttp.WSServerHandshakeError as error:
        assert error.status == 503
        return False
    await ws.close()
    return True


@in_world()
async def test_four_addresses_do_not_keep_him_out(w):
    for n in range(32):
        await w.socket(addr=f"198.51.100.{n % 4}:{n}")
    assert not await let_in(w, "198.51.100.1:99")
    assert (await w.browser(addr="192.0.2.77:1")).ready         # from an address that nobody has seen before


@in_world()
async def test_a_quarter_is_kept_for_where_he_has_logged_in(w):
    await (await w.browser(addr="[2001:db8:7:7::1]:443")).close()
    b = await w.browser()
    await crowd(w)
    assert not await let_in(w, "192.0.2.1:1")
    assert await let_in(w, HOME)
    assert await let_in(w, "[2001:db8:7:7:9:9:9:9]:80")         # another address of the same house
    assert not await let_in(w, "[2001:db8:7:8::1]:443")
    # the share for one address holds for these too, and so does the whole number
    mine = [await w.socket(addr=f"203.0.113.9:{n}") for n in range(8)]
    assert not await let_in(w, HOME)
    assert w.app.server.strangers.total() == 200
    assert (await b.ask("passkey_options"))["ok"] and not mine[0].closed


@in_world()
async def test_all_places_together(w):
    w.root.devices |= {f"d{n}": w.root.devices["laptop"] | {"id": f"d{n}"} for n in range(9)}
    for n in range(9):
        await w.browser(device=f"d{n}", addr=f"192.0.2.{n}:1")
    await crowd(w)
    for n in range(64):
        await w.socket(addr=f"192.0.2.{n // 8}:{n}")
    assert w.app.server.strangers.total() == 256
    assert not await let_in(w, "192.0.2.8:1")


@in_world()
async def test_it_is_kept_over_a_restart_and_for_30_days(w):
    await (await w.browser()).close()
    file = Path(w.dir, "known.json")
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert list(on_disk(w)) == ["203.0.113.9"] and list(on_disk(w)["203.0.113.9"]) == ["phone"]
    assert "Ajay" not in file.read_text()
    await w.restart()
    w.later(29 * DAY)
    await crowd(w)
    assert await let_in(w, HOME)
    w.later(2 * DAY)
    await eventually(lambda: not w.app.server.strangers and on_disk(w) == {})
    await crowd(w)
    assert not await let_in(w, HOME)


@in_world()
async def test_each_login_counts_anew(w):
    await w.browser()
    w.later(20 * DAY)
    await w.browser()
    assert w.app.clock.now() - on_disk(w)["203.0.113.9"]["phone"] < 5


@in_world()
async def test_a_removed_device_takes_its_addresses_along(w):
    await (await w.browser(device="phone")).close()
    await (await w.browser(device="laptop")).close()
    await (await w.browser(device="laptop", addr="192.0.2.5:1")).close()
    assert set(on_disk(w)) == {"203.0.113.9", "192.0.2.5"}
    del w.root.devices["laptop"]                # `sudo vpc remove`: nobody tells the agent
    w.later(61)
    await eventually(lambda: set(on_disk(w)) == {"203.0.113.9"})
    assert list(on_disk(w)["203.0.113.9"]) == ["phone"] and not w.app.known.has("192.0.2.5")
    del w.root.devices["phone"]
    w.later(61)
    await eventually(lambda: on_disk(w) == {})
    asked = len(w.root.of("admin"))
    w.later(61)
    await asyncio.sleep(0.1)
    assert len(w.root.of("admin")) == asked     # nothing to compare


@in_world()
async def test_turning_off_forgets_all(w):
    await w.browser()
    w.root.event("off")
    await eventually(lambda: on_disk(w) == {})
    w.app.known.add(HOME, "phone")              # a login that was on its way
    assert on_disk(w) == {}
    w.root.event("on")
    await eventually(lambda: not w.app.off)
    await (await w.browser()).close()
    assert on_disk(w)
    # turned off while the agent was away
    w.root.off = True
    await w.restart()
    await eventually(lambda: on_disk(w) == {})


def test_the_door_is_told(tmp_path, monkeypatch):
    door, log = tmp_path / "door", tmp_path / "log"
    door.write_text(DOOR)
    door.chmod(0o755)
    monkeypatch.setenv("VPCT_DOOR", str(log))

    def heard() -> list:
        lines = log.read_text().splitlines() if log.exists() else []
        return [json.loads(line[3:])["known"] for line in lines if line.startswith("in ")]

    async def run():
        async with World(door_bin=str(door)) as w:
            await eventually(lambda: heard() == [[]])
            await (await w.browser()).close()
            await eventually(lambda: heard()[1:] == [["203.0.113.9"]])
            await (await w.browser(device="laptop", addr="[2001:db8:1:2::9]:443")).close()
            both = ["203.0.113.9", "2001:db8:1:2::/64"]
            await eventually(lambda: heard()[2:] == [both])
            w.app.door.proc.kill()                              # it keeps nothing, so it hears it again
            await eventually(lambda: heard()[3:] == [both])
            await w.app.door.stop()
            await w.restart()
            await eventually(lambda: heard()[4:] == [both])
            del w.root.devices["laptop"]
            w.later(61)
            await eventually(lambda: heard()[-1] == ["203.0.113.9"])
            w.root.event("off")
            await eventually(lambda: heard()[-1] == [])
    asyncio.run(run())


@in_world()
async def test_at_most_200_and_the_oldest_goes(w):
    for n in range(201):
        w.app.known.add(f"10.0.{n // 200}.{n % 200}:1", "phone")
        w.later(1)
    assert len(on_disk(w)) == 200
    assert not w.app.known.has("10.0.0.0") and w.app.known.has("10.0.0.1") and w.app.known.has("10.0.1.0")


@in_world()
async def test_without_an_address_nothing_is_kept(w):
    await w.browser(addr="")
    assert on_disk(w) == {} and not w.app.known.has("")


@pytest.mark.parametrize("text", ["", "[1]", '{"203.0.113.9": 5}', '{"203.0.113.9": {"phone": "x"}}',
                                  '{"203.0.113.9": {}}'])
def test_a_file_that_was_damaged_keeps_nobody_out(text):
    @in_world()
    async def test(w):
        Path(w.dir, "known.json").write_text(text)
        await w.restart()
        assert (await w.browser()).ready and w.app.known.has("203.0.113.9")
        assert (await w.browser(addr="192.0.2.1:1")).ready
    test()


def test_a_full_disk_keeps_nobody_out(monkeypatch):
    @in_world()
    async def test(w):
        def full(path, data):
            raise OSError(errno.ENOSPC, "No space left on device")
        monkeypatch.setattr(known, "write_json", full)
        b = await w.browser()
        assert b.ready and w.app.known.has("203.0.113.9")
        w.root.event("off")
        assert await b.closed() == 4001
    test()
