"""The app's own cryptography (web/src/core/lib) against vpc-root: browser.mjs only copies what the app does, so the
two could agree with each other and not with the app."""

from vpc.tests.fixtures.rootdevices import PIN, Browser
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve, phone_seal

HARD = 'a"b\\c ~ 12'  # everything that the app has to escape when it writes the PIN into the seal (ASCII, contracts 7)


@scenario
async def test_what_the_app_signs_and_seals_vpc_root_takes(lab):
    app = Browser("appcrypto.mjs")
    try:
        async with lab() as it:
            it.browser = app
            phone = await it.ready()  # the pairing code, the signature of auth, the sealed PIN
            await phone.act("auth.pin.change", seal=phone.seal(pin=PIN, new_pin=HARD))
            answer = await it.op("bio_enroll", sid=phone.sid, seal=phone_seal(phone, pin=HARD))
            token = phone.reply(answer["reply"])["bio"]  # sealed back, and the app opens it
            await phone.act("auth.lock")
            assert (await phone.unlock(bio=token))["unlocked_until"]
            new = await Asking(it).ask()
            await approve(phone, new.number, pin=HARD)  # the number as the app works it out
            assert (await new.phone.auth(nonce=new.nonce))["unlocked_until"]
    finally:
        app.close()
