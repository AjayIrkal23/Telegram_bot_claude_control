"""Getting in: Telegram's data, pairing with a code, and `auth`."""

import hashlib
import hmac
import types
from urllib.parse import parse_qsl, urlencode

import pytest

from vpc.common.protocol import VpcError, b64u
from vpc.root.auth import telegram as init
from vpc.root.config import TELEGRAM_KEY
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401

# contracts 7: made by Telegram itself, from the tests of a public library
REAL = (
    "user=%7B%22id%22%3A279058397%2C%22first_name%22%3A%22Vladislav%20%2B%20-%20%3F%20%5C%2F%22%2C%22last_name%22%3A%22"
    "Kibenko%22%2C%22username%22%3A%22vdkfrost%22%2C%22language_code%22%3A%22ru%22%2C%22is_premium%22%3Atrue%2C%22"
    "allows_write_to_pm%22%3Atrue%2C%22photo_url%22%3A%22https%3A%5C%2F%5C%2Ft.me%5C%2Fi%5C%2Fuserpic%5C%2F320%5C%2F"
    "4FPEE4tmP3ATHa57u6MqTDih13LTOiMoKoLDRG4PnSA.svg%22%7D&chat_instance=8134722200314281151&chat_type=private&"
    "auth_date=1733584787&hash=2174df5b000556d044f3f020384e879c8efcab55ddea2ced4eb752e93e7080d6&signature="
    "zL-ucjNyREiHDE8aihFwpfR9aggP2xiAo3NSpfe-p7IbCisNlDKlo7Kb6G4D0Ao2mBrSgEk4maLSdv6MLIlADQ"
)


THEN, BOT_ID, USER = 1733584792, 7342037359, 279058397


def config(bot=BOT_ID, owner=USER):
    return types.SimpleNamespace(telegram_key=TELEGRAM_KEY, bot_ids=[1, bot], owner_ids=[owner], peer_bots=tuple)


def test_real_telegram_data_passes():
    assert init.verify(REAL, config(), THEN, init.AGE_AUTH) == USER


@pytest.mark.parametrize(
    "data, settings, now, code",
    [
        (REAL, config(bot=7), THEN, "bad_init_data"),
        (REAL, config(owner=7), THEN, "not_owner"),
        (REAL, config(), THEN + 13 * 3600, "bad_init_data"),
        (REAL, config(), THEN - 120, "bad_init_data"),
        (REAL.replace("private", "sender"), config(), THEN, "bad_init_data"),
        (REAL + "&chat_type=private", config(), THEN, "bad_init_data"),  # a name twice
        (REAL.replace("279058397", "279058398"), config(owner=279058398), THEN, "bad_init_data"),
        (REAL.split("&signature")[0], config(), THEN, "bad_init_data"),
        ("", config(), THEN, "bad_init_data"),
        (None, config(), THEN, "bad_init_data"),
        (REAL + "&a=" + "x" * 4096, config(), THEN, "bad_init_data"),
        ("a=1&a", config(), THEN, "bad_init_data"),
    ],
)
def test_other_telegram_data_does_not(data, settings, now, code):
    with pytest.raises(VpcError) as caught:
        init.verify(data, settings, now, init.AGE_AUTH)
    assert caught.value.code == code


def test_a_clock_that_is_behind_is_not_called_an_old_app():
    """Opening the app again, as the other text says, would never help."""
    with pytest.raises(VpcError) as caught:
        init.verify(REAL, config(), THEN - 120, init.AGE_AUTH)
    assert "clock" in caught.value.msg and "too long" not in caught.value.msg


def test_an_empty_field_belongs_to_what_telegram_signed(telegram):  # noqa: F811
    settings = types.SimpleNamespace(telegram_key=telegram.public, bot_ids=[7], owner_ids=[5], peer_bots=tuple)
    fields = {"auth_date": str(THEN), "start_param": "", "user": '{"id":5}'}
    signed = "7:WebAppData\n" + "\n".join(f"{key}={value}" for key, value in fields.items())
    data = urlencode({**fields, "signature": b64u(telegram.key.sign(signed.encode()))})
    assert init.verify(data, settings, THEN, init.AGE_AUTH) == 5


def test_who_has_the_bots_token_cannot_make_telegram_data():
    """girni holds the token: a `hash` that fits it proves nothing here."""
    token = f"{BOT_ID}:leaked"
    fields = {k: v for k, v in parse_qsl(REAL) if k not in ("hash", "signature")}
    text = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(key, text.encode(), hashlib.sha256).hexdigest()
    for forged in (fields, {**fields, "signature": "A" * 86}, {**fields, "signature": fields["hash"]}):
        with pytest.raises(VpcError):
            init.verify(urlencode(forged), config(), THEN, init.AGE_AUTH)


@scenario
async def test_a_phone_pairs_with_a_code_and_unlocks_with_the_pin(lab):
    async with lab() as it:
        await it.admin("pin", new_pin=PIN)
        phone = it.phone()
        paired = await phone.pair("Ajay's phone")  # checks the PC's mac in WebCrypto too
        assert set(paired) == {"device", "root_pub", "mac"}
        got = await phone.auth()
        assert set(got) == {"sid", "device", "unlocked_until", "methods", "pin_set", "root_pub", "look_until", "first",
                            "epoch"}                            # contracts 5.1 ready, 6.2, 25.4
        assert got["device"] == {"id": phone.device, "label": "Ajay's phone", "door": "tg", "phone": True,
                                 "control": True, "own": True}
        assert got["unlocked_until"] is None and got["methods"] == ["pin"] and got["pin_set"]
        until = (await phone.unlock())["unlocked_until"]
        assert abs(until - it.core.clock.wall() - 900) < 3
        assert await it.op("check", sid=phone.sid) == {
            "unlocked": True,
            "unlocked_until": until,
            "door": "tg",
            "device": phone.device,
            "look_until": None,         # contracts 8, what the web login adds
            "control": True,
            "first": None,
            "temp": False,
            "login": False,
        }
        assert [line["ev"] for line in it.audit()] == ["start", "lock_all", "pair", "auth", "unlock"]


@scenario
async def test_a_code_works_once_for_five_minutes_and_three_tries(lab):
    async with lab() as it:
        code = (await it.admin("pair"))["code"]
        assert len(code) == 26
        await it.phone("one").pair(code=code)
        await refused(it.phone("two").pair(code=code), "refused")
        code = (await it.admin("pair"))["code"]
        it.pass_time(301)
        await refused(it.phone("two").pair(code=code), "refused")
        code = (await it.admin("pair"))["code"]
        wrong = "A" * 26
        for left in (2, 1, 0):
            assert (await refused(it.phone("two").pair(code=wrong), "refused")).extra == {"tries_left": left}
        await refused(it.phone("two").pair(code=code), "refused")  # the right one comes too late
        assert len(it.core.devices.all) == 1


@scenario
async def test_a_stranger_at_the_browser_door_cannot_use_up_the_code_of_his_phone(lab):
    async with lab() as it:
        code = (await it.admin("pair"))["code"]
        for _ in range(9):
            await refused(it.phone("stranger", tg=False).pair(code="A" * 26), "refused")
        await refused(it.phone("web", tg=False).pair(code=code), "refused")
        await it.phone().pair(code=code)
        await refused(it.phone("two").pair(code=code), "refused")


@scenario
async def test_a_new_code_ends_the_one_before_and_locking_ends_both(lab):
    async with lab() as it:
        old = (await it.admin("pair"))["code"]
        await it.admin("pair")
        await refused(it.phone().pair(code=old), "refused")
        code = (await it.admin("pair"))["code"]
        await it.admin("lock_all", root=False)
        await refused(it.phone().pair(code=code), "refused")


@scenario
async def test_pairing_wants_fresh_telegram_data_and_a_page_of_ours(lab):
    async with lab() as it:
        phone = it.phone()
        old = it.telegram.init_data(it.core.clock.wall() - 3700)
        for change, code in (
            ({"init_data": old}, "bad_init_data"),
            ({"origin": "https://evil.example"}, "refused"),
            ({"init_data": it.telegram.init_data(it.core.clock.wall(), user=5)}, "not_owner"),
        ):
            who = phone._who
            phone._who = lambda who=who, change=change, **more: {**who(**more), **change}
            await refused(phone.pair(), code)
            phone._who = who
        await phone.pair()


@scenario
async def test_auth_proves_the_key_of_the_device_over_this_nonce(lab):
    async with lab() as it:
        phone, other = it.phone(), it.phone("other")
        await refused(phone.auth(), "unknown_device")
        await phone.pair()
        nonce = (await it.op("nonce"))["nonce"]
        await refused(
            phone.auth(sig=it.browser("auth", name="other", host=it.host, nonce=nonce), nonce=nonce), "bad_signature"
        )
        await refused(
            phone.auth(sig=it.browser("auth", name="phone", host="pc-girni.docketrun.in", nonce=nonce)), "bad_signature"
        )
        await refused(phone.auth(nonce=nonce), "bad_args")  # spent by the try above
        await phone.auth()
        with pytest.raises(VpcError):
            await phone.auth(init_data=None)  # a Telegram device without Telegram
        await refused(phone.auth(init_data=it.telegram.init_data(it.core.clock.wall() - 13 * 3600)), "bad_init_data")
        await refused(phone.auth(origin="https://evil.example"), "refused")
        nonce = (await it.op("nonce"))["nonce"]
        it.pass_time(61)
        await refused(phone.auth(nonce=nonce), "bad_args")
        await other.pair()
        await it.admin("remove", root=False, device=other.device)
        await refused(other.auth(), "revoked")


@scenario
async def test_a_device_of_the_other_page_is_another_device(lab):
    async with lab(shared=True) as it:
        phone = it.phone(page="girni")
        await phone.pair()
        await phone.auth()
        phone.origin = it.settings["origins"][0]
        await refused(phone.auth(), "bad_signature")
