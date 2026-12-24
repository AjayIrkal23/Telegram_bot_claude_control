"""What the app inside Telegram shows before any PIN: the whole activity, with names of files, projects and addresses."""
from vpc.common import registry
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


@scenario
async def test_the_log_is_open_while_locked(lab):
    async with lab() as it:
        phone = await it.ready()
        await phone.act("rfiles.mkdir", {"path": str(it.folder / "Offer to Mr X (secret)")})
        await it.op("log", sid=phone.sid, ev="use", detail={"act": "claude.login", "args": {"email": "private@example.org"}})
        await phone.act("auth.lock")
        await refused(phone.act("rfiles.list", {"path": "/", "hidden": False, "sort": "name", "desc": False, "page": 0}), "locked")
        rows = (await phone.act("vpc.audit", {"limit": 50}))["result"]["rows"]
        shown = [row["detail"]["args"] for row in rows if row["ev"] in ("act", "use")]
        print("LOCKED, AND SHOWN:", shown)
        assert any("secret" in str(one) for one in shown) and any("private@" in str(one) for one in shown)
    print("L:", [i for i, e in registry.load().items() if e["level"] == "L"])
