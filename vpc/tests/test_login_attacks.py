"""Attacks on the web login through all layers (tests.md 2, scenario 26; security.md 8): guessing from many addresses,
recorded and altered logins, passes that are not good, a clock that nobody set. Every program is the real one."""
import asyncio
import hashlib
import json
import statistics
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from vpc.common.protocol import b64u, lp, unb64u
from vpc.tests.data.login.world import (HOME, MERCY, NEEDS_GO, OTHER, PASSWORD, PIN, USER, WRONG, Web, act, admin, chat,
                                        phone, restart_root, root_hello, run, there, told, trusted, world)  # noqa: F401

pytestmark = NEEDS_GO
LAB = "pc-lab.docketrun.in"


async def guess(world, number: int, **given) -> dict:
    """One try of a stranger, from one of fifty addresses."""
    async with Web(world, addr=f"127.0.1.{number % 50 + 1}") as stranger:
        return await stranger.login(**{"password": WRONG} | given)


def test_four_hundred_wrong_tries_from_fifty_addresses_do_not_shut_him_out(world):
    async def test():
        async with Web(world) as first:
            assert (await first.login())["t"] == "signed_in"
        codes = [(await guess(world, number))["code"] for number in range(200)]
        async with phone(world) as his:                  # opened now: a page that nobody reads is cut after a while
            # while it goes on: his known browser from a new address, a code from the PC, the number from his phone
            async with Web(world, addr="127.0.5.5", same=first) as known:
                assert (await known.login())["t"] == "signed_in"
            async with Web(world, addr="127.0.5.6") as coded:
                assert (await coded.by_code())["device"]["control"] is True
            async with Web(world, addr="127.0.5.7") as numbered:
                assert (await numbered.by_number(his))["device"]["control"] is True
            codes += [(await guess(world, number))["code"] for number in range(200, 400)]
            assert codes == ["wrong_login"] * 60 + ["busy"] * 340
            refused = await guess(world, 7, password=PASSWORD)          # the right word helps a stranger no longer
            assert refused["code"] == "busy" and refused["extra"]["why"] in ("minutes", "day")
            assert (await act(his, "vpc.login.get"))["data"]["closed_until"]
            assert len(await told(world, "Somebody is trying passwords")) == 1
        await restart_root(world, HOME)                                  # the counters are on the disk
        assert (await guess(world, 8))["code"] == "busy"
        world.later(3601)
        assert (await guess(world, 9))["code"] == "wrong_login"
    run(test())


def test_the_digits_from_his_phone_open_one_place_and_never_lift_not_me(world):
    async def test():
        for number in range(60):
            await guess(world, number)
        async with phone(world) as his:
            code = (await act(his, "vpc.login.allow"))["data"]["code"]
            wrong = "00000000" if code != "00000000" else "11111111"
            for given in ({}, {"window": wrong}):
                async with Web(world, addr="127.0.3.1") as stranger:
                    assert (await stranger.login(**given))["code"] == "busy"
            async with Web(world, addr="127.0.3.2") as away:
                assert (await away.login(window=code))["t"] == "signed_in"
            # "Not me" without a device, through the real ctl: the password opens nothing, with the digits neither
            assert await chat(world, HOME, "not_me") == {"done": "now"}
            code = (await act(his, "vpc.login.allow"))["data"]["code"]
            for given in ({}, {"window": code}):
                async with Web(world, addr="127.0.3.3") as late:
                    got = await late.login(**given)
                    assert got["code"] == "login_held" and got["msg"] == (             # ui-shell.md 4.4
                        "This password lets nobody in any more. Set a new one in the app inside Telegram, or at the PC: "
                        "sudo vpc login.")
        await restart_root(world, HOME)
        assert (await guess(world, 1, password=PASSWORD))["code"] == "login_held"
    run(test())


def test_a_wrong_name_and_a_wrong_password_get_the_same_answer_in_the_same_time(world):
    async def timed(address: str, pc: str = HOME, **given) -> tuple[float, dict]:
        async with Web(world, pc, addr=address) as web:
            await web.connect()
            message = web.login_message(**given)
            began = time.perf_counter()
            await web.ws.send_json(message)
            answer = await web.said("signed_in", "refused", seconds=30)
            return time.perf_counter() - began, answer

    async def test():
        spent, said = {"name": [], "password": [], "none": []}, []
        for number in range(12):                        # in turn, so that a busy machine counts for all alike
            for kind, given in (("name", {"user": "nobody_here"}), ("password", {"password": WRONG}),
                                ("none", {"pc": OTHER})):        # a PC that has no web login at all
                seconds, answer = await timed(f"127.0.2.{len(said) + 1}", **given)
                spent[kind].append(seconds)
                said.append((answer["code"], answer["msg"], answer["extra"]))
        assert said == [("wrong_login", "Name or password is wrong.", {})] * 36
        middle = {kind: statistics.median(times) for kind, times in spent.items()}
        assert max(middle.values()) <= min(middle.values()) * 1.10, middle
        assert min(middle.values()) > 0.05                                    # the slow hash ran for all three
    run(test())


async def answer(web, message: dict) -> str:
    """What the socket that is open says to this message: the code of a refusal, else its kind."""
    await web.ws.send_json(message)
    got = await web.said("signed_in", "refused", "ready")
    return got.get("code") or got["t"]


def test_a_recorded_altered_or_replayed_login_opens_nothing(world):
    async def test():
        async with Web(world) as web, Web(world, addr="127.0.4.1") as thief:
            await web.connect()
            login = web.login_message()
            await web.ws.send_json(login)
            assert (await web.said("signed_in", "refused"))["t"] == "signed_in"
            await web.ws.send_json(login)                                   # one login for a number
            assert (await web.said("refused"))["code"] == "bad_args"
            auth = {"t": "auth", "device": web.device, "platform": "browser",
                    "sig": web.sign(lp("vpc1 auth", web.pc.host, unb64u(web.hello["nonce"])))}
            for recorded in (login, auth):
                await thief.connect()
                assert await answer(thief, recorded) == "bad_signature"
            ct = bytearray(unb64u(login["seal"]["ct"]))
            ct[0] ^= 1
            await web.connect()
            altered = web.login_message()
            altered["seal"] = altered["seal"] | {"ct": b64u(bytes(ct))}
            assert await answer(web, altered) == "bad_args"
            await thief.connect()                        # his sealed words inside the thief's own, signed message
            assert await answer(thief, thief.login_message() | {"seal": login["seal"]}) == "bad_args"
            await web.connect()
            assert await answer(web, auth) == "bad_signature"       # the old `auth` on a new socket of his
    run(test())


def signed_pass(key, fields: dict) -> str:
    said = json.dumps(fields, separators=(",", ":")).encode()
    r, s = decode_dss_signature(key.sign(lp("vpc1 pass", said), ec.ECDSA(hashes.SHA256())))
    return f"{b64u(said)}.{b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def test_a_pass_that_is_not_good_opens_nothing_and_says_why(world):
    other_host = world.pcs[OTHER].host

    async def test():
        async with Web(world) as web, phone(world) as mine, phone(world, OTHER) as theirs:
            await trusted(world, mine, theirs)
            await web.signed_in()

            async def pass_of(host: str = other_host) -> str:
                return (await web.ask("login_pass", host=host))["data"]["pass"]

            async def at_other(text: str, who=None) -> dict:
                async with Web(world, OTHER, origin=MERCY, same=who or web) as other:
                    await other.connect()
                    return await other.auth(pub=b64u(other.pub), **{"pass": text})

            async def why(text: str, **given) -> tuple:
                got = await at_other(text, **given)
                assert got["t"] == "refused" and got["code"] == "pass_refused", got
                return got["extra"]["why"], got["msg"]

            untrusted = ("untrusted", f"{OTHER} takes no login of {HOME} any more.")
            good = await pass_of()
            fields = json.loads(unb64u(good.split(".")[0]))
            assert fields["host"] == other_host and PASSWORD not in json.dumps(fields) and USER not in json.dumps(fields)
            changed = b64u(json.dumps(fields | {"own": False}, separators=(",", ":")).encode())
            assert await why(f"{changed}.{good.split('.')[1]}") == untrusted
            assert await why(signed_pass(ec.generate_private_key(ec.SECP256R1()), fields)) == untrusted
            its_own = load_pem_private_key((world.pcs[OTHER].dir / "root/root_key.pem").read_bytes(), None)
            assert await why(signed_pass(its_own, fields)) == untrusted          # signed by that PC's own key
            assert await why("not.a-pass") == untrusted
            async with Web(world) as thief:
                assert await why(good, who=thief) == untrusted            # for another browser's key
            root_pub = (await asyncio.to_thread(root_hello, world, OTHER))["root_pub"]
            assert (await act(mine, "vpc.login.show", {"host": LAB, "root_pub": root_pub}))["ok"]
            assert await why(await pass_of(LAB)) == untrusted             # for another PC
            assert (await at_other(await pass_of()))["t"] == "ready"
            stale = await pass_of()
            world.later(3700)
            assert await why(stale) == ("old", "That pass has run out. Sign in again.")
            await restart_root(world, OTHER, clock_synced=False)
            assert await why(await pass_of()) == ("clock", f"The clock of {OTHER} is wrong.")
            await restart_root(world, HOME, clock_synced=False)
        clockless = (f"The clock of {HOME} is not set yet. Try again in a minute, or open {world.pcs[HOME].host} "
                     "in a browser and take a code or a number.")
        async with Web(world) as fresh:
            got = await fresh.login()
            assert (got["code"], got["msg"]) == ("clock_wrong", clockless)
        async with Web(world, same=web) as back:                        # it signed in before: it still looks
            await back.connect()
            assert (await back.auth())["t"] == "ready"
            got = await back.ask("login_pass", host=other_host)
            assert (got["code"], got["msg"]) == ("clock_wrong", f"The clock of {HOME} is wrong.")
    run(test())


def test_a_pc_takes_the_password_from_its_own_page_alone(world):
    async def test():
        await admin(world, OTHER, "login_set", user=USER, password=PASSWORD)     # as long as it stands alone
        async with Web(world, OTHER, origin=MERCY) as elsewhere:
            assert (await elsewhere.login())["code"] == "wrong_login"
        async with Web(world, OTHER) as own:
            assert (await own.login())["t"] == "signed_in"
    run(test())


def test_a_body_signed_before_a_lock_opens_nothing_after_the_next_unlock(world):
    async def test():
        async with phone(world) as his:
            his.seq = 100
            held = json.dumps({"sid": his.ready["sid"], "seq": 200, "epoch": his.epoch, "act": "vpc.login.get",
                               "args": {}})
            sig = his.sign(lp("vpc1 act", his.pc.host, hashlib.sha256(held.encode()).digest()))
            assert (await his.signed("auth.lock"))["ok"]
            assert (await his.ask("unlock", seal=his.seal(pin=PIN)))["ok"]
            got = await his.ask("root", body=held, sig=sig)
            assert (got["code"], got["msg"]) == ("locked", "This was signed before the last lock.")
    run(test())
