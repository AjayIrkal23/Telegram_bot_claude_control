"""user.delete, user.admin, user.password: who is never touched."""

import os

import pytest

from vpc.root.verbs import users
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401

ME = os.getuid()
PASSWD = f"""root:x:0:0:root:/root:/bin/bash
daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin
nobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin
tester:x:{ME}:{ME}:Tester,,,:/home/tester:/usr/bin/zsh
second:x:{ME}:{ME}:The same person under another name:/home/second:/bin/bash
anna:x:{ME + 1}:{ME + 1}:Anna:/home/anna:/bin/bash
web:x:{ME + 2}:{ME + 2}:Web:/srv/web:/bin/bash
guest:x:{ME + 3}:{ME + 3}:Guest:/home/tester:/bin/bash
odd:x:{ME + 4}:{ME + 4}:Odd:/home/..:/bin/bash
"""
SECRET = "Gr\u00fc\u00dfe: & 'x'"


def pc(sudo="tester", *more) -> list[dict]:
    return [
        *more,
        {"argv": ["getent", "passwd"], "out": PASSWD},
        {"argv": ["getent", "group", "sudo"], "out": f"sudo:x:27:{sudo}\n"},
    ]


def runs(it) -> list[list[str]]:
    return [argv for argv in it.argvs() if argv[0] not in ("getent", "busctl")]


@pytest.fixture
def given(monkeypatch):
    """What programs get on standard input."""
    seen = []

    def watch(it):
        real = it.core.runner.__class__.__call__

        def run(self, argv, input=None, *rest):
            if input is not None:
                seen.append((argv[0], input))
            return real(self, argv, input, *rest)

        monkeypatch.setattr(it.core.runner.__class__, "__call__", run)
        return seen

    return watch


@pytest.fixture(autouse=True)
def homes(monkeypatch, tmp_path):
    monkeypatch.setattr(users, "HOMES", str(tmp_path))
    return tmp_path


@pytest.mark.parametrize(
    "act, args",
    [
        ("user.delete", {"remove_files": False}),
        ("user.admin", {"on": False}),
        ("user.admin", {"on": True}),
        ("user.password", {}),
    ],
)
@scenario
async def test_who_is_never_touched(lab, act, args):
    async with lab(answers=pc("tester,anna")) as it:
        for name in ("tester", "second", "root", "daemon", "nobody"):
            await refused(it.verb(act, {"name": name, **args}, {"password": SECRET}), "refused")
        for name in ("ghost", "-r", "", "anna\n"):
            await refused(it.verb(act, {"name": name, **args}, {"password": SECRET}), "not_found")
        assert runs(it) == []


@scenario
async def test_his_own_password_stays_and_he_hears_why(lab):
    async with lab(answers=pc()) as it:
        error = await refused(it.verb("user.password", {"name": "tester"}, {"password": SECRET}), "refused")
        assert error.msg == "sudo for Claude uses the stored password."


@scenario
async def test_delete(lab):
    async with lab(answers=pc("tester,anna")) as it:
        await it.verb("user.delete", {"name": "anna", "remove_files": False})
        assert runs(it) == [["userdel", "--", "anna"]]


@scenario
async def test_delete_with_the_files(lab, monkeypatch):
    monkeypatch.setattr(users, "HOMES", "/home")
    async with lab(answers=pc()) as it:
        await it.verb("user.delete", {"name": "anna", "remove_files": True})
        assert runs(it) == [["userdel", "-r", "--", "anna"]]
        for name, home in (("web", "/srv/web"), ("guest", "/home/tester"), ("odd", "/home/..")):
            error = await refused(it.verb("user.delete", {"name": name, "remove_files": True}), "refused")
            assert home in error.msg and len(runs(it)) == 1


@scenario
async def test_the_user_is_gone_but_the_files_are_not(lab, monkeypatch):
    monkeypatch.setattr(users, "HOMES", "/home")
    left = {"argv": ["userdel"], "rc": 12, "err": "userdel: error removing directory /home/anna\n"}
    async with lab(answers=pc("tester", left)) as it:
        error = await refused(it.verb("user.delete", {"name": "anna", "remove_files": True}), "failed")
        assert "anna is deleted" in error.msg and "/home/anna" in error.msg


@pytest.mark.parametrize("act, args", [("user.delete", {"remove_files": False}), ("user.admin", {"on": False})])
@scenario
async def test_the_last_administrator_stays(lab, act, args):
    async with lab(answers=pc("anna")) as it:
        await refused(it.verb(act, {"name": "anna", **args}), "refused")
        assert runs(it) == []
        await it.verb(act, {"name": "web", **args})  # who has no rights is not the last one
        assert len(runs(it)) == 1


@pytest.mark.parametrize("on, word", [(True, "add"), (False, "delete")])
@scenario
async def test_administrator_rights(lab, on, word):
    async with lab(answers=pc("tester,anna")) as it:
        await it.verb("user.admin", {"name": "anna", "on": on})
        assert runs(it) == [["gpasswd", f"--{word}=anna", "--", "sudo"]]


@scenario
async def test_a_new_password(lab, given):
    async with lab(answers=pc()) as it:
        seen = given(it)
        await it.verb("user.password", {"name": "anna"}, {"password": SECRET})
        assert runs(it) == [["chpasswd"]] and seen == [("chpasswd", f"anna:{SECRET}\n")]


@scenario
async def test_when_the_pc_does_not_say_who_is_there(lab):
    async with lab() as it:
        await refused(it.verb("user.delete", {"name": "anna", "remove_files": True}), "failed")
        await refused(it.verb("user.add", {"name": "ben", "admin": False}, {"password": SECRET}), "failed")
        assert runs(it) == []
