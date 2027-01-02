"""Joining and the web login wired into the real Core of vpc-root (contracts 8, 16, 25, 27): no part is added by the
test, as `peered` of test_peer_root_lab does."""
import fcntl
import json
import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from vpc.common.protocol import VpcError, b64u
from vpc.root.auth.keys import RootKey
from vpc.root.verbs import packages  # noqa: F401 - the area must be there for the package actions
from vpc.tests.fixtures.rootdevices import BOT, HOSTS, OWNER, PIN
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import PASSWORD, USER, with_login

OTHER_BOT = 555000111


def point() -> str:
    key = ec.generate_private_key(ec.SECP256R1()).public_key()
    return b64u(key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))


def card(name: str = "box", shared: bool = False, **more) -> dict:
    return {"name": name, "host": f"pc-{name}.docketrun.in", "system": "linux", "shared": shared,
            "root_pub": point(), **more}


@scenario
async def test_the_real_core_has_the_list_and_answers_the_agent_and_the_setup(lab):
    async with lab() as it:
        assert await it.op("peer_state") == {"invite": None, "joining": None, "peers": {}}
        status = await it.admin("status", root=False)
        assert status["joining"] is None and status["invite"] is None
        it.core.peers.add(card(), "mine", inviter=True)
        assert await it.admin("forget", root=False, name="box") is True and not it.core.peers.all
        for cmd, more in (("leave", {"purge": False}), ("reload", {}), ("setup", {"on": False}),
                          ("bot", {"token": "1:x"}), ("join", {"line": "x", "others_use_it": False})):
            await refused(it.admin(cmd, root=False, **more), "refused")
        assert await it.admin("leave", purge=False) is True


@scenario
async def test_the_op_caa_writes_the_files_of_the_list_anew(lab):
    async with lab() as it:
        assert await it.op("caa", caa=True) is True
        assert json.loads((it.folder / "page.json").read_text())["caa"] is True
        assert {"event": "pcs"} in it.events


@scenario
async def test_telegram_data_of_the_bot_of_a_peer_opens_the_door(lab, telegram):
    async with lab() as it:
        it.core.peers.add(card(bot_id=OTHER_BOT), "mine", inviter=True)
        signed = telegram.init_data(it.core.clock.signed(), OWNER, OTHER_BOT)
        from vpc.root.auth import telegram as check
        assert check.verify(signed, it.core.config, it.core.clock.signed(), 3600) == OWNER
        it.settings["bot_ids"] = [BOT]
        it.core.config.reload()                                  # a reload keeps the peers' bots
        assert check.verify(signed, it.core.config, it.core.clock.signed(), 3600) == OWNER


@scenario
async def test_the_token_of_the_bot_that_failed_reaches_the_phones(lab):
    async with lab() as it:
        told = []

        async def tell(**given):
            told.append(given)
            return True
        it.core.push = type("Push", (), {"tell": staticmethod(tell), "lapse": lambda self: None})()
        assert await it.op("notice", kind="bot", view="pcs", tag="pcs", text="Telegram no longer takes it.")
        await it.settle(lambda: told)
        assert told[0]["kind"] == "access" and told[0]["view"] == "pcs"


@scenario
async def test_a_lock_by_a_shared_pc_is_said_in_the_chat_with_the_way_to_take_it_off(lab):
    async with lab() as it:
        it.core.peers.add(card("girni", shared=True), "mine", inviter=True)
        said = []
        it.core.notices._put = lambda method, payload, *rest, **more: said.append(payload)
        host = card("girni")["host"]
        assert await it.op("notice", kind="away", view="pcs", tag="pcs", text="anything", locked_by=host)
        assert "girni locked your PCs." in said[0]["text"]
        button = said[0]["reply_markup"]["inline_keyboard"][0][0]
        assert button["text"] == "Take girni off the list" and button["web_app"]["url"].endswith("view=pcs")
        await refused(it.op("notice", kind="away", view="pcs", tag="pcs", text="x", locked_by="no.such.host"),
                      "not_found")


@scenario
async def test_the_setup_says_which_code_comes_and_only_that_one_is_silent(lab):
    async with lab() as it:
        said = []
        it.core.notices.say = lambda text, *a, **k: said.append(text)
        assert await it.admin("setup", on=True, code="a" * 64) is True
        it.core.store.edit_quietly("state", lambda new: new.update(code="a" * 64))
        it.core.notices.code_changed()
        assert not said
        it.core.notices.code_changed()                           # the same change a second time is news
        it.core.store.edit_quietly("state", lambda new: new.update(code="b" * 64))
        await it.admin("setup", on=True, code="c" * 64)
        it.core.notices.code_changed()
        assert len(said) == 2


@scenario
async def test_no_setup_starts_over_a_planned_restart_or_a_package_change(lab):
    async with lab() as it:
        it.core.changes.all = lambda: [{"kind": "count", "seconds_left": 600}]
        error = await refused(it.admin("setup", on=True), "refused")
        assert error.msg.startswith("A restart is planned at ") and error.msg.endswith("Cancel it first.")
        it.core.changes.all = lambda: []
        it.core.jobs.each = lambda: iter([{"state": "running", "kind": "pkg.apt.upgrade"}])
        assert "Packages" in (await refused(it.admin("setup", on=True), "refused")).msg
        assert await it.admin("setup", on=False) is True


@scenario
async def test_while_a_setup_runs_power_and_packages_are_busy(lab):
    async with lab() as it:
        phone = await it.ready()
        held = os.open(it.core.config.setup_lock, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(held, fcntl.LOCK_EX)
            for act, args in (("power.reboot", {"delay_min": 5}), ("pkg.apt.refresh", {})):
                await refused(phone.act(act, args, seal=phone.seal(pin=PIN)), "busy")
        finally:
            os.close(held)
        assert "change" in await phone.act("power.reboot", {"delay_min": 5}, seal=phone.seal(pin=PIN))


@scenario
async def test_reload_takes_the_new_settings_and_the_new_token(lab):
    async with lab() as it:
        it.settings.update(pc="renamed", host="pc-renamed.docketrun.in")
        (it.folder / "root.json").write_text(json.dumps(it.settings))
        (it.folder / "bot.env").write_text("TELEGRAM_BOT_TOKEN=123:" + "n" * 35 + "\n")
        assert await it.admin("reload") is True
        assert (it.core.config.pc, it.core.key.host, it.core.audit.pc) == (
            "renamed", "pc-renamed.docketrun.in", "renamed")
        assert it.core.notices.api.config.token.startswith("123:")
        (it.folder / "root.json").write_text("{")
        await refused(it.admin("reload"), "failed")
        assert it.core.config.pc == "renamed"


@scenario
async def test_a_pc_of_his_alone_that_joins_a_shared_one_ends_its_web_login_with_a_notice(lab):
    async with lab(shared=True) as it:
        await with_login(it)
        said = []
        say = it.core.notices.say
        it.core.notices.say = lambda text, *a, **k: (said.append(text), say(text, *a, **k))
        it.core.peers.add(card("girni-two", shared=True), "mine", inviter=True)
        assert not said
        it.core.peers.add(card("laptop"), "theirs")
        assert said == [f"The web login of {it.pc} has ended, because laptop belongs to it now."]


@scenario
async def test_the_yes_to_alone_ends_the_web_login_with_a_notice(lab):
    async with lab(shared=True) as it:
        await with_login(it)
        other = card("laptop", shared=True)
        it.core.peers.add(other, "theirs")
        it.core.peers.all[other["host"]]["claims_alone"] = "asked"
        said = []
        it.core.notices.login_ended = said.append
        it.core.peers.alone(other["host"], True)
        assert said == ["laptop"]


@scenario
async def test_the_notice_of_a_sign_in_does_not_deny_control_that_a_browser_has(lab):
    async with lab() as it:
        said = []
        it.core.notices.say = lambda text, *a, **k: said.append(text)
        entry = {"id": "d" * 16, "browser": "Chrome on Windows", "login": {"round": 1}, "control": True}
        it.core.notices.signed_in(entry)
        assert said[-1].endswith("with your password. It controls this PC as before.")
        it.core.notices.signed_in({**entry, "control": False})
        assert said[-1].endswith("It can look, not control.")


@scenario
async def test_not_me_says_that_a_trust_ended(lab):
    async with lab() as it:
        it.core.login.write(trusts={"host": HOSTS["girni"], "key": point(), "round": 0})
        assert await it.admin("not_me", root=False) == {"done": "now", "trust_ended": True}
        assert await it.admin("not_me", root=False) == {"done": "already"}


@scenario
async def test_a_pin_that_is_not_ascii_is_refused(lab):
    async with lab() as it:
        for pin in ("48261á", "４８２６１９", "pin 4826\t"):
            await refused(it.admin("pin", new_pin=pin), "bad_args")
        assert await it.admin("pin", new_pin="pin 48 26!") is True


@scenario
async def test_the_root_key_answers_an_exchange_without_handing_out_the_private_half(lab, tmp_path):
    one, two = RootKey(tmp_path / "one.pem", "a"), RootKey(tmp_path / "two.pem", "b")
    assert one.exchange(two.public) == two.exchange(one.public) and len(one.exchange(two.public)) == 32
    try:
        one.exchange(b"\x04" + b"\0" * 64)
    except VpcError as error:
        assert error.code == "bad_args"
    else:
        raise AssertionError("a point off the curve was taken")
