"""What anybody on the internet can send to vpc-root, and random bytes: refusals only, and it goes on."""

import asyncio
import os
import random

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from vpc.common.protocol import VpcError
from vpc.root import ops
from vpc.root.auth import keys
from vpc.tests.fixtures.rootlab import b64u, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire  # noqa: F401

FIVE = {
    "auth": {"nonce", "device", "sig", "platform", "init_data", "addr", "origin"},
    "pair": {"nonce", "pub", "label", "platform", "mac", "init_data", "addr", "origin"},
    "web_begin": {"nonce", "pub", "commit", "addr", "origin"},
    "web_reveal": {"nonce", "req", "n_b", "browser", "os", "own", "addr", "origin"},
    "web_resume": {"nonce", "req", "sig", "addr", "origin"},
}
# may be left out and then says nothing; test_login_root_pass.py hands them rubbish, `own` of `pair` is a yes or no
OPTIONAL = {"auth": {"pub", "pass"}, "pair": {"own"}, "web_begin": {"window"}}


@scenario
async def test_broken_input_in_every_field_of_a_strangers_messages_is_refused(lab, capfd):
    """auth, pair, web_begin, web_reveal and web_resume are what anybody on the internet can send."""
    async with lab() as it:
        phone = await it.ready()
        await it.settle(lambda: it.telegram.calls)
        it.telegram.calls.clear()
        code = (await it.admin("pair"))["code"]
        dice = random.Random(7)
        rubbish = [
            None,
            "",
            "\0",
            "A",
            "é" * 30,
            "<b>",
            "A" * 42,
            "A" * 87,
            "=" * 44,
            "../../etc",
            0,
            -1,
            1e309,
            True,
            [],
            {},
            [[]],
            "\ud800",
            "x" * 20000,
            "user=%7B&auth_date=1&signature=AA",
            "a=b&" * 900,
            b64u(os.urandom(65)),
            b64u(b"\x04" + b"\0" * 64),
            b64u(b"\x04" + b"\xff" * 64),
            "0" * 16,
        ]
        rubbish += [
            b64u(dice.randbytes(size)) for size in (1, 7, 15, 17, 31, 33, 48, 63, 66, 90)
        ]  # none of a right length
        host = it.host
        count = 0
        for op, names in FIVE.items():
            assert set(ops.OPS[op][1]) == names | OPTIONAL.get(op, set())
            for name in sorted(names):
                for value in rubbish:
                    nonce = (await it.op("nonce"))["nonce"]
                    who = phone._who()
                    good = {
                        "nonce": nonce,
                        "device": phone.device,
                        "platform": "android",
                        "label": "x",
                        **who,
                        "sig": it.browser("auth", name="phone", host=host, nonce=nonce),
                        "pub": it.browser("pub", name="new"),
                        "commit": "A" * 43,
                        "req": "A" * 22,
                        "n_b": "A" * 43,
                        "browser": "chrome",
                        "os": "linux",
                        "own": True,
                        "mac": it.browser("pair_mac", name="new", host=host, secret=code),
                    }
                    # rename and address are free text; without init_data `pair` is a browser that knows the code
                    if (
                        name in ("label", "addr", "init_data")
                        and op == "pair"
                        or (name, op) in (("platform", "auth"), ("addr", "auth"), ("addr", "web_begin"))
                    ):
                        good["nonce"] = "A" * 43
                    try:
                        await it.op(op, **{**{k: v for k, v in good.items() if k in names}, name: value})
                    except VpcError as error:
                        assert error.code in (
                            "bad_args",
                            "unknown_device",
                            "revoked",
                            "bad_signature",
                            "bad_init_data",
                            "not_owner",
                            "door_closed",
                            "not_found",
                            "refused",
                            "busy",
                        ), (op, name, value)
                    else:
                        raise AssertionError((op, name, value))
                    count += 1
        assert count == sum(map(len, FIVE.values())) * len(rubbish)
        assert list(it.core.devices.all) == [phone.device]
        assert " at " not in capfd.readouterr().err.replace("audit", "")  # nothing broke on the way
        await phone.auth()
        await asyncio.sleep(0.1)
        assert it.telegram.calls == []


def test_a_key_or_an_object_in_another_form_is_refused():
    public = ec.generate_private_key(ec.SECP256R1()).public_key()
    whole = public.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    assert keys.public_key(whole)
    short = public.public_bytes(Encoding.X962, PublicFormat.CompressedPoint)  # a second id for the same key
    for point in (short, whole[:-1], whole + b"\0", b"\x06" + whole[1:], b""):
        with pytest.raises(VpcError):
            keys.public_key(point)
    for text in ('{"a": NaN}', '{"a": -Infinity}', '{"a": 1, "a": 2}', "[1]", "7", '{"a":' * 100_000):
        with pytest.raises(ValueError):
            keys.strict_json(text)


@scenario
async def test_strangers_cannot_fill_the_log(lab):
    async with lab() as it:
        phone = it.phone()
        for _ in range(200):
            await refused(phone.auth(), "unknown_device")
        assert len(it.audit("auth_fail")) == 30
        it.pass_time(3601)
        await refused(phone.auth(), "unknown_device")
        assert it.audit("auth_fail")[-1]["detail"]["more"] == 170


@scenario
async def test_random_bytes_do_not_stop_the_service(lab):
    async with lab() as it:
        dice = random.Random(11)
        for _ in range(30):
            async with Wire(it) as wire:
                wire.writer.write(b"\n".join(dice.randbytes(dice.randrange(200)) for _ in range(20)))
        async with Wire(it) as wire:
            assert (await wire.ask("hello"))["ok"]
