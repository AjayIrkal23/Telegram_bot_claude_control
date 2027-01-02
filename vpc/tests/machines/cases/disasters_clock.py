"""The clock of a PC gone wrong (test-machines.md 5; contracts 25.5): moved two days while the app runs, and a machine that
starts years off without a time server. A test machine takes its time from chrony, so stopping it takes the server away."""
import asyncio
import json
import os
import time

import aiohttp
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from vpc.common.protocol import b64u, lp, unb64u
from vpc.tests.e2e.client import RAW
from vpc.tests.machines import device as phones
from vpc.tests.machines.bench import phone
from vpc.tests.machines.case import Case, again, keep, pause, says, sh, until
from vpc.tests.machines.cases.disasters import MINE, changed, everything_runs, old_again
from vpc.tests.machines.cases.page_login import NAME, PASSWORD, _set
from vpc.tests.machines.cases.push import pushed, subscribe
from vpc.tests.machines.flows import HOME

CERTS = f"cd {HOME}/.local/state/vpc/certs && sha256sum -- * | sort -k2"
YEAR, DAY = 365 * 86400, 86400


async def web_login(world) -> dict:
    """A browser that was never here signs in with the password as the page does (25.2): what the PC says to it."""
    browser = phones.Device(world.s, world.s.who["host"])
    async with browser:
        await browser.connect()
        host, nonce = browser.pc.host, unb64u(browser.hello["nonce"])
        own = ec.generate_private_key(ec.SECP256R1())
        theirs = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64u(browser.hello["root_pub"]))
        key = HKDF(hashes.SHA256(), 32, nonce, b"vpc1 login").derive(own.exchange(ec.ECDH(), theirs))
        iv, text = os.urandom(12), json.dumps({"user": NAME, "password": PASSWORD}).encode()
        seal = {"epk": b64u(own.public_key().public_bytes(*RAW)), "iv": b64u(iv),
                "ct": b64u(AESGCM(key).encrypt(iv, text, lp("vpc1 login", host, browser.pub)))}
        await browser.ws.send_json({"t": "login", "pub": b64u(browser.pub), "browser": "chrome", "os": "linux",
                                    "sig": browser.sign(lp("vpc1 login try", host, nonce)), "own": True, "seal": seal})
        while True:
            got = await asyncio.wait_for(browser.ws.receive(), 30)
            if got.type != aiohttp.WSMsgType.TEXT:
                raise AssertionError(f"the line ended without an answer to the password ({got.data})")
            said = json.loads(got.data)
            if said["t"] in ("signed_in", "refused"):
                return said


async def certificates(world) -> str:
    return await sh(world.m, CERTS)


def orders(world) -> int:
    """How often Let's Encrypt (Pebble here) was asked for a certificate."""
    log = world.s.out / "pebble.log"
    return log.read_text(errors="replace").count("order-plz") if log.is_file() else 0


async def no_time_server(world) -> None:
    await sh(world.m, "systemctl stop chrony")


async def time_server(world) -> None:
    await sh(world.m, "systemctl start chrony")

    async def synced():
        return (await sh(world.m, "timedatectl show -p NTPSynchronized --value")).strip() == "yes"
    await until("the time server has set the clock", synced, 180, 3)


async def off_by(world) -> float:
    """Seconds by which the machine's clock is away from the right time."""
    return int(await sh(world.m, "date +%s")) - time.time()


async def locked_out(world) -> str:
    """A phone that has not unlocked: what it is told when it asks for something."""
    await again(world, unlock=False)
    try:
        await world.d.act("settings.list", {"panel": "keyboard"})
    except Exception as error:                          # noqa: BLE001 - the refusal is what is asked for
        return str(error)
    raise AssertionError("after the clock moved a phone that has not unlocked is let in")


async def notified(world) -> float:
    """A test notification reaches the push service; how long its signature still counts."""
    since = len(world.s.push.kept)
    await world.d.act("push.test", {})
    await pushed(world, since, "", "This is a test from")
    return world.s.push.kept[since]["claims"]["exp"] - time.time()


# ---- two days ahead, two days back, then right

async def jumped(world):
    says(await sh(world.m, "date +%s"), r"\A\d+")
    await _set(world, PASSWORD)
    await subscribe(world, ["job"])
    before = await certificates(world), orders(world), await notified(world)
    await no_time_server(world)
    seen = []
    for jump in ("+2 days", "-4 days"):                 # two days ahead, then two days behind the right time
        await world.d.act("auth.lock", {})              # this phone alone: "Lock everything" would end its notifications
        await sh(world.m, f"date -s '{jump}'")
        locked = await locked_out(world)
        refused = await web_login(world)
        await world.d.unlock(world.s.who["pin"])        # the PIN does not ask the clock
        got = await changed(world)
        await old_again(world, got, earliest=45)        # the way back is still a minute
        seen.append({"jump": jump, "off (s)": round(await off_by(world)), "locked phone": locked,
                     "web login": refused})
        await again(world)
    await time_server(world)
    return before, seen


async def nobody_got_in(world, got):
    (certs, asked, _), seen = got
    await again(world)
    life = await notified(world)                        # push recovers by itself
    after = await certificates(world)
    keep(world, "clock.json", {"jumps": seen, "off at the end (s)": round(await off_by(world)),
                               "push signature counts for (s)": round(life), "certificates": after,
                               "orders": [asked, orders(world)], "web login at the end": await web_login(world)})
    assert [abs(one["off (s)"]) > DAY for one in seen] == [True, True], f"the clock did not move: {seen}"
    assert all(one["web login"].get("code") == "clock_wrong" for one in seen), f"the web login: {seen}"
    assert 0 < life <= DAY, f"a push service takes a signature of up to a day, this one counts {life:.0f} s"
    assert (after, orders(world)) == (certs, asked), "a certificate was ordered or thrown away"


# ---- the machine starts years off

async def started_off(world, years: int) -> dict:
    """The machine starts with its clock `years` off and no time server; ten minutes later one answers."""
    when = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() + years * YEAR))
    world.m.extra = ("-rtc", f"base={when}")
    await world.m.shutdown()
    await world.m.start()
    at_start = await off_by(world)
    if years < 0:       # systemd moves an older clock on to its own build date: set by hand, the app started under it
        await sh(world.m, f"date -u -s {when} && systemctl restart vpc-root claude-rc-bot && {MINE} restart vpc-agent "
                          "&& (pkill -x vpc-door || true)")
        await everything_runs(world)
    off = await off_by(world)
    await again(world, 240)                             # the PIN works at once
    new = await phone(world.m, world.s)                 # and so does a code
    await new.__aexit__(None, None, None)
    said = {"years": years, "off right after the start (years)": round(at_start / YEAR, 1),
            "off (years)": round(off / YEAR, 1), "web login": await web_login(world),
            "certificates": await certificates(world), "orders": orders(world)}
    await pause(600)
    said |= {"certificates after ten minutes": await certificates(world), "orders after ten minutes": orders(world)}
    await time_server(world)
    await again(world, 240)
    return said | {"off with a server (s)": round(await off_by(world)), "web login then": await web_login(world),
                   "certificates then": await certificates(world), "orders then": orders(world),
                   "push then (s)": round(await notified(world))}


async def years_off(world):
    says(await sh(world.m, "date +%Y"), r"\A20\d\d")
    await _set(world, PASSWORD)
    await subscribe(world, ["job"])
    first = await web_login(world)                      # it works while the clock is right
    certs, asked = await certificates(world), orders(world)
    await sh(world.m, "systemctl disable chrony")       # no time server at the next start
    seen = []
    for years in (-4, 4):
        seen.append(await started_off(world, years))
        await sh(world.m, "systemctl disable chrony")
    return first, certs, asked, seen


async def years_recovered(world, got):
    first, certs, asked, seen = got
    keep(world, "clock.json", {"at first": first, "certificates": certs, "orders": asked, "starts": seen})
    assert first["t"] == "signed_in", f"the web login before anything: {first}"
    for one in seen:
        name = f"started {one['years']} years off"
        assert abs(one["off (years)"]) > 1, f"{name}: the clock was not off: {one}"
        assert one["web login"].get("code") == "clock_wrong", f"{name}: the web login: {one['web login']}"
        assert abs(one["off with a server (s)"]) < 60, f"{name}: the clock is still wrong: {one}"
        assert one["web login then"]["t"] == "signed_in", f"{name}: the web login then: {one['web login then']}"
        assert 0 < one["push then (s)"] <= DAY, f"{name}: the push signature: {one}"
        for when in ("", " after ten minutes", " then"):
            assert (one[f"certificates{when}"], one[f"orders{when}"]) == (certs, asked), \
                f"{name}: a certificate was ordered or thrown away{when}"


CASES: dict[str, Case] = {
    "disaster.clock_jumps": Case(jumped, nobody_got_in, breaks=True, limit=900),
    "disaster.clock_years": Case(years_off, years_recovered, breaks=True, limit=2400),
}
