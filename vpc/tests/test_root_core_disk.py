"""When the disk is full or broken: no PIN is checked uncounted, and nobody is locked out for good."""

import errno
import os

from vpc.root import store
from vpc.root.auth import pin as module
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import SHIPPED_N, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import phone_seal  # noqa: F401


def counted(monkeypatch) -> list:
    """Every check that really compares."""
    seen, real = [], module.matches

    def matches(entry, pin):
        seen.append(pin)
        return real(entry, pin)

    monkeypatch.setattr(module, "matches", matches)
    return seen


@scenario
async def test_no_pin_is_checked_when_the_try_cannot_be_written_down(lab, monkeypatch):
    async with lab() as it:
        phone = await it.ready()
        await it.admin("lock_all")
        seen = counted(monkeypatch)
        real = os.pwrite

        def broken(*_):
            raise OSError(errno.EIO, "broken disk")

        monkeypatch.setattr(store.os, "pwrite", broken)
        for _ in range(7):
            await refused(
                phone.unlock(),
                "failed"
                if len(seen) == 0 and it.core.store.state["wrong"].get(phone.device, {"count": 0})["count"] < 5
                else "locked_out",
            )
        assert seen == []
        monkeypatch.setattr(store.os, "pwrite", real)
        it.pass_time(901)
        await phone.unlock()  # not for good


@scenario
async def test_he_still_gets_in_when_the_disk_is_full(lab, monkeypatch):
    async with lab() as it:
        phone = await it.ready()
        await it.admin("lock_all")
        real = os.pwrite

        def pwrite(fd, data, at):
            if at + len(data) > os.fstat(fd).st_blocks * 512:
                raise OSError(errno.ENOSPC, "No space left on device")
            return real(fd, data, at)

        monkeypatch.setattr(store.os, "pwrite", pwrite)
        monkeypatch.setattr("vpc.root.audit.os.write", lambda *_: (_ for _ in ()).throw(OSError(errno.ENOSPC, "full")))
        await refused(phone.unlock(pin="999111"), "wrong_pin")
        await phone.unlock()
        await phone.auth()
        assert (await it.op("check", sid=phone.sid))["unlocked"]
