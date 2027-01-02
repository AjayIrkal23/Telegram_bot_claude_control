"""Passkeys that no honest browser sends: other kinds of keys, cut or strange answers, too many of them, and one that
belongs to a browser which was connected anew."""

import json

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa

from vpc.common.protocol import VpcError, b64u, unb64u
from vpc.root.auth import passkey, unlock
from vpc.tests.fixtures.rootdevices import PIN
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.test_root_core_passkey import make, show


def spki(key) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def test_only_the_two_kinds_of_keys_that_the_app_asks_for_are_taken():
    p256, p384 = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP384R1())
    big, small = [rsa.generate_private_key(public_exponent=65537, key_size=size) for size in (2048, 1024)]
    assert passkey._key(spki(p256), -7) and passkey._key(spki(big), -257)
    wrong = [(p256, -257), (big, -7), (p384, -7), (small, -257), (ed25519.Ed25519PrivateKey.generate(), -8), (p256, None)]
    for key, alg in wrong:
        with pytest.raises(VpcError) as error:
            passkey._key(spki(key), alg)
        assert error.value.code == "refused"
    with pytest.raises(VpcError):
        passkey._key(b"no key at all", -7)


def test_the_part_of_the_browser():
    """An older browser leaves crossOrigin out, and that is no frame in somebody else's page."""
    good = {"type": "webauthn.get", "challenge": b64u(b"q" * 32), "origin": "https://pc.docketrun.in"}
    for form, right in (
        (good, True),
        ({**good, "crossOrigin": False}, True),
        ({**good, "crossOrigin": True}, False),
        ({**good, "crossOrigin": None}, False),
        ({**good, "challenge": 5}, False),
        ({**good, "challenge": "é"}, False),
        ({k: v for k, v in good.items() if k != "challenge"}, False),
    ):
        try:
            passkey._client(json.dumps(form).encode(), "webauthn.get", b"q" * 32, "https://pc.docketrun.in")
            assert right, form
        except VpcError as error:
            assert not right and error.code == "refused", form


@scenario
async def test_an_answer_that_is_cut_or_of_another_form_is_refused_and_not_broken(lab):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await make(pc)
        await pc.act("auth.lock")

        async def answer() -> dict:
            asked = await it.op("passkey_options", sid=pc.sid)
            return it.browser(
                "passkey_get", name="pc", challenge=asked["challenge"], origin=pc.origin, rp=asked["rp_id"]
            )

        for form in ({}, [], "x", None, {"id": "AA"}):
            await answer()  # each has its own question
            await refused(pc.unlock(passkey=form), "bad_args")
        await refused(pc.unlock(passkey={**await answer(), "more": 1}), "bad_args")
        whole = await answer()
        cut = b64u(unb64u(whole["auth_data"])[:32])
        for change in ({"auth_data": cut}, {"auth_data": ""}, {"client_data": b64u(b"[")}, {"client_data": b64u(b"{}")}):
            error = await refused(pc.unlock(passkey={**await answer(), **change}), "refused")
            assert "not accepted" in error.msg
        assert (await it.op("check", sid=pc.sid))["unlocked"] is False


@scenario
async def test_the_id_of_a_new_passkey_is_the_one_that_the_authenticator_names(lab):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")

        async def made(**change) -> dict:
            asked = await it.op("passkey_options", sid=pc.sid)
            given = {"challenge": asked["challenge"], "origin": pc.origin, "rp": asked["rp_id"]}
            return {**it.browser("passkey_create", name="pc", **given), **change}

        for change in ({"cred_id": "B" * 22}, {"spki": "AA"}, {"alg": -257}):
            await refused(pc.act("passkey_register", await made(**change), seal=pc.seal(pin=PIN)), "refused")
        short = await made()
        data = unb64u(short["auth_data"])
        short |= {"auth_data": b64u(data[:53] + bytes([0, 2]) + data[55:57]), "cred_id": b64u(data[55:57])}
        await refused(pc.act("passkey_register", short, seal=pc.seal(pin=PIN)), "refused")
        assert it.core.store.devices["passkeys"] == {}


@scenario
async def test_a_passkey_is_registered_once_and_there_is_an_end_to_them(lab, monkeypatch):
    async with lab() as it:
        monkeypatch.setattr(unlock, "PASSKEYS_MAX", 2)
        one, two = [await it.ready(name, tg=False, platform="browser") for name in ("one", "two")]
        monkeypatch.setattr(passkey, "register", lambda *_: ("same", {"spki": "", "alg": -7, "rp": "x", "count": 0}))
        await make(one)
        await refused(make(two), "refused")
        assert it.core.store.devices["passkeys"]["same"]["devices"] == [one.device]
        monkeypatch.undo()
        monkeypatch.setattr(unlock, "PASSKEYS_MAX", 2)
        await make(one)
        assert "Too many" in (await refused(make(two), "refused")).msg


@scenario
async def test_connected_anew_a_browser_has_no_passkey_of_before(lab):
    """A code from his phone is the way back when the passkey is lost, so the PIN has to do then."""
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await make(pc)
        await pc.pair()
        assert it.core.store.devices["passkeys"] == {}
        assert (await pc.auth())["methods"] == ["pin"]
        await pc.unlock()


@scenario
async def test_a_passkey_shown_before_the_lock_is_shown_again_after_it(lab):
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        await make(pc)
        for lock in ("his own", "everything"):
            await pc.act("auth.lock")
            it.pass_time(86400)
            await phone.auth()
            await pc.auth()
            assert (await show(pc))["need"] == "pin"
            if lock == "everything":
                await it.admin("lock_all", root=False)
            else:
                it.core.sessions.lock(pc.device, "revoked")
            await refused(pc.unlock(), "refused")
            await show(pc)
            await pc.unlock()


@scenario
async def test_a_page_in_telegram_has_no_passkey(lab):
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        await make(pc)
        asked = await it.op("passkey_options", sid=pc.sid)
        given = {"challenge": asked["challenge"], "origin": phone.origin, "rp": asked["rp_id"]}
        error = await refused(phone.unlock(passkey=it.browser("passkey_get", name="pc", **given)), "refused")
        assert "only in a browser" in error.msg
