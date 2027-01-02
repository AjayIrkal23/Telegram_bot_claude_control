"""user.*: who may never be touched, and a password that only goes through standard input."""

import asyncio
import json
import os

import pytest

from vpc.common.protocol import VpcError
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


@scenario
async def test_two_devices_cannot_take_the_last_two_administrators_at_once(lab, monkeypatch):
    """Both would see the other one still there, and then nobody could use sudo."""
    admins = {"anna", "web"}

    def run(self, argv, *_):
        if argv[:2] == ["getent", "passwd"]:
            return 0, PASSWD, ""
        if argv[:2] == ["getent", "group"]:
            return 0, f"sudo:x:27:{','.join(sorted(admins))}\n", ""
        if argv[0] in ("userdel", "gpasswd"):
            admins.discard(argv[-1] if argv[0] == "userdel" else argv[1].partition("=")[2])
        return 0, "", ""

    async with lab() as it:
        monkeypatch.setattr(it.core.runner.__class__, "__call__", run)
        done = await asyncio.gather(it.verb("user.delete", {"name": "anna", "remove_files": False}),
                                    it.verb("user.admin", {"name": "web", "on": False}), return_exceptions=True)
    assert len(admins) == 1 and sorted(type(end).__name__ for end in done) == ["NoneType", "VpcError"]


@scenario
async def test_deleting_much_is_not_cut_off_in_the_middle(lab, monkeypatch):
    """A home folder of a colleague may take minutes to delete; a userdel that is killed leaves half of it."""
    real = None

    def run(self, argv, input=None, timeout=60, *rest):
        if argv[0] == "userdel" and timeout < 300:
            raise VpcError("timeout", "userdel took too long.")
        return real(self, argv, input, timeout, *rest)

    async with lab(answers=pc()) as it:
        real = it.core.runner.__class__.__call__
        monkeypatch.setattr(it.core.runner.__class__, "__call__", run)
        monkeypatch.setattr(users, "HOMES", "/home")
        await it.verb("user.delete", {"name": "anna", "remove_files": True})
        assert runs(it) == [["userdel", "-r", "--", "anna"]]


@scenario
async def test_a_new_user(lab, given):
    async with lab(answers=pc()) as it:
        seen = given(it)
        args = {"name": "ben", "full": "Ben B.", "admin": True}
        await it.verb("user.add", args, {"password": SECRET})
        assert runs(it) == [
            ["useradd", "-m", "-s", "/bin/bash", "-c", "Ben B.", "--", "ben"],
            ["chpasswd"],
            ["gpasswd", "--add=ben", "--", "sudo"],
        ]
        assert seen == [("chpasswd", f"ben:{SECRET}\n")]


@scenario
async def test_without_a_full_name_and_without_rights(lab):
    async with lab(answers=pc()) as it:
        await it.verb("user.add", {"name": "ben", "admin": False}, {"password": SECRET})
        assert runs(it) == [["useradd", "-m", "-s", "/bin/bash", "-c", "", "--", "ben"], ["chpasswd"]]


@scenario
async def test_the_password_stands_in_no_command_no_log_and_no_error(lab, capfd):
    fails = {"argv": ["chpasswd"], "rc": 1, "err": f"chpasswd: line 1: {SECRET} is no good\n"}
    async with lab(answers=pc("tester", fails)) as it:
        phone = await it.ready()
        for act, args in (("user.add", {"name": "ben", "admin": False}), ("user.password", {"name": "anna"})):
            seal = phone.seal(pin=PIN, secret={"password": SECRET})
            error = await refused(phone.act(act, args, seal=seal), "failed")
            assert SECRET not in error.msg
        files = [p for p in it.folder.rglob("*") if p.is_file() and p.suffix != ".pem" and p.parent != it.fixtures]
        text = "".join(p.read_text() for p in files)
        assert SECRET not in text and json.dumps(SECRET)[1:-1] not in text
        captured = capfd.readouterr()
        assert SECRET not in captured.out + captured.err


@pytest.mark.parametrize("password", [None, "", "short", 12345678, "a" * 201, "anna:x\nroot:hacked!", "tab\there12"])
@scenario
async def test_what_is_no_password(lab, password):
    """A second line would be a second user for chpasswd: root, for example."""
    async with lab(answers=pc()) as it:
        secret = {} if password is None else {"password": password}
        await refused(it.verb("user.password", {"name": "anna"}, secret), "bad_args")
        await refused(it.verb("user.add", {"name": "ben", "admin": False}, secret), "bad_args")
        assert runs(it) == []


@pytest.mark.parametrize("name", ["", "-r", "Ben", "ben:0", "a b", "0ben", "ben\n", "anna", "root", "../x", "ben$"])
@scenario
async def test_what_is_no_new_name(lab, name):
    async with lab(answers=pc()) as it:
        there = name in ("anna", "root")
        added = it.verb("user.add", {"name": name, "admin": False}, {"password": SECRET})
        await refused(added, "refused" if there else "bad_args")
        assert runs(it) == []


@pytest.mark.parametrize("full", ["a:b", "a,b", "a\nroot::0:0", "a\x1b[1m"])
@scenario
async def test_a_full_name_cannot_make_a_field_of_its_own(lab, full):
    async with lab(answers=pc()) as it:
        args = {"name": "ben", "full": full, "admin": True}
        await refused(it.verb("user.add", args, {"password": SECRET}), "bad_args")
        assert runs(it) == []


@pytest.mark.parametrize("breaks", [["chpasswd"], ["gpasswd"]])
@scenario
async def test_a_user_that_is_half_made_goes_again(lab, breaks):
    async with lab(answers=pc("tester", {"argv": breaks, "rc": 1})) as it:
        args = {"name": "ben", "admin": True}
        await refused(it.verb("user.add", args, {"password": SECRET}), "failed")
        assert runs(it)[-1] == ["userdel", "-r", "--", "ben"]


@scenario
async def test_and_when_it_does_not_go_he_hears_it(lab):
    broken = [{"argv": ["chpasswd"], "rc": 1}, {"argv": ["userdel"], "rc": 1}]
    async with lab(answers=pc("tester", *broken)) as it:
        args = {"name": "ben", "admin": True}
        error = await refused(it.verb("user.add", args, {"password": SECRET}), "failed")
        assert "ben is there now, but only half made" in error.msg


@pytest.mark.parametrize("rc, back", [(12, [["userdel", "-r", "--", "ben"]]), (9, []), (1, [])])
@scenario
async def test_only_an_account_that_was_made_here_is_taken_back(lab, rc, back):
    """12: made, but without its folder. 9: somebody has made one of that name meanwhile."""
    fails = {"argv": ["useradd"], "rc": rc, "err": "useradd: it did not work\n"}
    async with lab(answers=pc("tester", fails)) as it:
        args = {"name": "ben", "admin": True}
        error = await refused(it.verb("user.add", args, {"password": SECRET}), "failed")
        assert "it did not work" in error.msg and runs(it)[1:] == back


@scenario
async def test_an_old_home_folder_is_never_taken_over(lab, homes):
    """Taking the half made user back would delete it."""
    (homes / "ben").mkdir()
    async with lab(answers=pc()) as it:
        args = {"name": "ben", "admin": False}
        await refused(it.verb("user.add", args, {"password": SECRET}), "refused")
        assert runs(it) == []
