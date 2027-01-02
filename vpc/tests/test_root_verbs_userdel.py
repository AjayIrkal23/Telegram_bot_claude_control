"""user.delete of a home folder that takes minutes: he hears that it goes on, and in the end how it went."""

import asyncio
import os
import threading

import pytest

from vpc.root.verbs import users
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401

ME = os.getuid()
PASSWD = f"""root:x:0:0:root:/root:/bin/bash
tester:x:{ME}:{ME}:Tester,,,:/home/tester:/usr/bin/zsh
anna:x:{ME + 1}:{ME + 1}:Anna:/home/anna:/bin/bash
web:x:{ME + 2}:{ME + 2}:Web:/home/web:/bin/bash
"""
WITH_FILES = {"name": "anna", "remove_files": True}


@pytest.fixture
def slow(monkeypatch):
    """A userdel that takes until `slow.go` is set, and then ends with `slow.rc`."""

    class Slow:
        go, rc, limit = threading.Event(), 0, 0
        ran: list = []

    it = Slow()
    it.ran = []

    def run(self, argv, input=None, timeout=60, *rest):
        if argv[:2] == ["getent", "passwd"]:
            return 0, PASSWD, ""
        if argv[:2] == ["getent", "group"]:
            return 0, "sudo:x:27:tester\n", ""
        if argv[0] != "busctl":
            it.ran.append(argv)
        if argv[0] == "userdel":
            it.limit = timeout
            assert it.go.wait(10)
            return it.rc, "", "userdel: it did not work\n" if it.rc else ""
        return 0, "", ""

    monkeypatch.setattr("vpc.root.runner.Runner.__call__", run)
    monkeypatch.setattr(users, "HOMES", "/home")
    monkeypatch.setattr(users, "PATIENCE", 0.05)
    monkeypatch.setattr(users, "TURN", 0.05)
    yield it
    it.go.set()


@pytest.mark.parametrize("rc, ev, code", [(0, "act", None), (12, "act_fail", "failed"), (1, "act_fail", "failed")])
@scenario
async def test_he_hears_that_it_goes_on_and_the_log_says_how_it_ended(lab, slow, rc, ev, code):
    """The app waits 90 s for an answer. Without one he would not know whether the user is gone."""
    slow.rc = rc
    async with lab() as it:
        error = await refused(it.verb("user.delete", WITH_FILES), "timeout")
        assert "anna" in error.msg and "goes on" in error.msg and it.audit("act", "act_fail") == []
        slow.go.set()
        await it.settle(lambda: it.audit(ev))
        said = it.audit(ev)[0]["detail"]
        assert (said["act"], said["args"], said.get("code")) == ("user.delete", WITH_FILES, code)
        assert slow.ran == [["userdel", "-r", "--", "anna"]] and slow.limit >= 600


@scenario
async def test_meanwhile_the_next_change_of_a_user_is_refused_and_does_not_hang(lab, slow):
    """It would wait for minutes, be given up by the app, and then happen after all."""
    async with lab() as it:
        await refused(it.verb("user.delete", WITH_FILES), "timeout")
        for act, args in (("user.admin", {"name": "web", "on": False}),
                          ("user.delete", {"name": "web", "remove_files": False})):
            await refused(it.verb(act, args), "busy")
        assert len(slow.ran) == 1
        slow.go.set()
        await it.settle(lambda: it.audit("act"))
        await it.verb("user.admin", {"name": "web", "on": True})
        assert slow.ran[1:] == [["gpasswd", "--add=web", "--", "sudo"]]


@scenario
async def test_a_refusal_does_not_keep_the_others_out(lab, slow):
    slow.go.set()
    async with lab() as it:
        for _ in range(2):
            await refused(it.verb("user.delete", {"name": "tester", "remove_files": False}), "refused")
        done = await asyncio.gather(*(it.verb("user.admin", {"name": n, "on": True}) for n in ("anna", "web")))
        assert done == [None, None]
