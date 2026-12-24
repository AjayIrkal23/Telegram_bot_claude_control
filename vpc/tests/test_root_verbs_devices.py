"""drive.unlock and apps.snap_connect."""

import pytest

from vpc.tests.data.root_verbs.drives import ANSWER, DISK, GET, OPEN, SNAP, STICK
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401

SECRET = {"passphrase": "Geheim & lang"}
UNLOCK = ["udisksctl", "unlock", "--no-user-interaction", "--key-file=/dev/stdin", "--block-device=/dev/sda2"]


def writes(it) -> list[list[str]]:
    return [argv for argv in it.argvs() if argv[:5] != GET and argv[:2] != ["snap", "connections"]]


@pytest.mark.parametrize("name", ["sda2", "bbbb-2", "by-uuid-bbbb-2", STICK])
@scenario
async def test_a_locked_stick_by_any_name_that_stays(lab, name, monkeypatch):
    async with lab(answers=[ANSWER]) as it:
        given, real = [], it.core.runner.__class__.__call__

        def run(self, argv, input=None, *rest):
            given.append(input)
            return real(self, argv, input, *rest)

        monkeypatch.setattr(it.core.runner.__class__, "__call__", run)
        assert await it.verb("drive.unlock", {"id": name}, SECRET) is None
        assert writes(it) == [UNLOCK] and given[-1] == "Geheim & lang"  # as it is: a line break would belong to it


@pytest.mark.parametrize(
    "name, code",
    [
        ("nvme0n1p3", "refused"),  # the system's own disk
        (DISK, "refused"),
        (OPEN, "refused"),  # open already
        ("sda1", "not_found"),  # not encrypted
        ("sdz9", "not_found"),
        ("", "not_found"),
        ("/", "not_found"),
    ],
)
@scenario
async def test_other_drives(lab, name, code):
    async with lab(answers=[ANSWER]) as it:
        await refused(it.verb("drive.unlock", {"id": name}, SECRET), code)
        assert writes(it) == []


@pytest.mark.parametrize("secret", [{}, {"passphrase": ""}, {"passphrase": 5}, {"passphrase": "x" * 1025}])
@scenario
async def test_no_passphrase(lab, secret):
    async with lab(answers=[ANSWER]) as it:
        await refused(it.verb("drive.unlock", {"id": "sda2"}, secret), "bad_args")
        assert it.argvs() == []


@scenario
async def test_a_wrong_passphrase_is_not_repeated(lab, capfd):
    fails = {"argv": UNLOCK, "rc": 1, "err": "Error unlocking /dev/sda2: Geheim & lang\n"}
    async with lab(answers=[ANSWER, fails]) as it:
        phone = await it.ready()
        error = await refused(phone.act("drive.unlock", {"id": "sda2"}, seal=phone.seal(secret=SECRET)), "failed")
        files = [p for p in it.folder.rglob("*") if p.is_file() and p.suffix != ".pem" and p.parent != it.fixtures]
        captured = capfd.readouterr()
        assert "Geheim" not in error.msg + "".join(p.read_text() for p in files) + captured.out + captured.err


@scenario
async def test_udisks_does_not_answer(lab):
    async with lab() as it:
        await refused(it.verb("drive.unlock", {"id": "sda2"}, SECRET), "failed")


# what a snap may use


@pytest.mark.parametrize("on, word", [(True, "connect"), (False, "disconnect")])
@scenario
async def test_a_plug_of_a_snap(lab, on, word):
    async with lab(answers=[{"argv": ["snap", "connections", "--", "firefox"], "out": SNAP}]) as it:
        await it.verb("apps.snap_connect", {"snap": "firefox", "plug": "camera", "on": on})
        assert writes(it) == [["snap", word, "--", "firefox:camera"]]


@pytest.mark.parametrize(
    "snap, plug, code",
    [
        ("firefox", "mpris", "not_found"),  # a slot, not a plug
        ("firefox", "nothing", "not_found"),
        ("firefox", "camera other:camera", "bad_args"),
        ("firefox", "", "bad_args"),
        ("firefox", "-x", "bad_args"),
        ("--help", "camera", "bad_args"),
        ("fire:fox", "camera", "bad_args"),
    ],
)
@scenario
async def test_only_plugs_that_it_has(lab, snap, plug, code):
    async with lab(answers=[{"argv": ["snap", "connections"], "out": SNAP}]) as it:
        await refused(it.verb("apps.snap_connect", {"snap": snap, "plug": plug, "on": True}), code)
        assert writes(it) == []
