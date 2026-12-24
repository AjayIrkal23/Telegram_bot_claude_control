"""An unlocked phone in a stranger's hand, hours after the owner's last fingerprint."""
from vpc.root.verbs import terminals
from vpc.tests.fixtures.rootdevices import PIN
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401


@scenario
async def test_hours_later_a_new_connection_gets_a_root_terminal_without_any_proof(lab):
    async with lab() as it:
        phone = await it.ready()
        phone.sealed = phone.seal(pin=PIN)
        token = phone.reply((await it.op("bio_enroll", sid=phone.sid, seal=phone.sealed))["reply"])["bio"]
        await phone.act("auth.lock")
        got = await it.op("unlock", sid=phone.sid, seal=phone.seal(bio=token))
        print("unlocked by finger for", got["unlocked_until"] - it.core.clock.wall())
        await it.op("end", sid=phone.sid)                   # he closes the app
        it.pass_time(3 * 3600 + 3000)                       # 3 h 50 min later somebody opens it
        await phone.auth()
        made = await phone.act("term.root.new", {"folder": str(it.folder), "cols": 80, "rows": 24})
        print("root terminal without PIN or finger:", made)
        await it.verb("term.root.close", {"id": made["result"]["id"] if "result" in made else made["id"], "everything": True})
        await terminals.tmux(it.core, "kill-server")
