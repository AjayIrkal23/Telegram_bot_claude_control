"""One socket carries the login and the `auth` after it (contracts 25.2), and `pair` says whose computer it is (5.2).
The agent has only the number of its `hello` for both."""
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import browser_of, fields, with_login


@scenario
async def test_the_login_and_the_auth_after_it_go_over_one_number(lab):
    async with lab() as it:
        await with_login(it)
        web = browser_of(it)
        given = await fields(it, web)
        web.device = (await it.op("login", **given))["device"]
        await refused(it.op("login", **given), "bad_args")          # one login for a number, however it ends
        answer = await web.auth(nonce=given["nonce"])
        assert answer["look_until"] > it.core.clock.wall()
        await refused(web.auth(nonce=given["nonce"]), "bad_args")   # and one auth
        await refused(it.op("login", **given), "bad_args")


@scenario
async def test_a_computer_that_is_not_his_is_connected_only_while_it_is_there(lab):
    async with lab() as it:
        await it.ready()
        entries = []
        for name, own in (("cafe", False), ("mine", True), ("older page", None)):
            web, code = browser_of(it, name, "198.51.100.9"), (await it.admin("pair"))["code"]
            answer = await it.op("pair", nonce=(await it.op("nonce"))["nonce"], pub=it.browser("pub", name=name),
                                 label=name, platform="browser", addr=web.addr, origin=web.origin,
                                 mac=it.browser("pair_mac", name=name, host=it.host, secret=code),
                                 **({} if own is None else {"own": own}))
            entries.append(it.core.devices.all[answer["device"]])
        assert [entry["temp"] for entry in entries] == [True, False, False]
