"""pkg.apt.*, pkg.snap.*, pkg.firmware.update: exactly the commands of contracts 10.3, the simulation before them."""

import json

import pytest

from vpc.root.verbs.packages import apt_argv
from vpc.tests.data.root_verbs.packages import (
    APT,
    INSTALL,
    NAMES,
    NOTHING,
    REMOVE_HTOP,
    REMOVE_NM,
    REMOVE_PYTHON,
    TRY,
    UPGRADE,
    tried,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401

APT_ACTS = ("pkg.apt.upgrade", "pkg.apt.install", "pkg.apt.remove")


def runs(it) -> list[list[str]]:
    return [argv for argv in it.argvs() if argv != NAMES["argv"] and "-s" not in argv[:2]]


def test_the_lines_that_the_sheet_shows_too():
    assert apt_argv("upgrade", []) == [*APT, "dist-upgrade"]
    assert apt_argv("upgrade", ["curl", "htop"]) == [*APT, "install", "--only-upgrade", "--", "curl", "htop"]
    assert apt_argv("install", ["cowsay"]) == [*APT, "install", "--", "cowsay"]
    assert apt_argv("remove", ["htop"]) == [*APT, "remove", "--", "htop"]


@pytest.mark.parametrize(
    "act, args, text, line",
    [
        ("pkg.apt.upgrade", {}, UPGRADE, ["dist-upgrade"]),
        ("pkg.apt.upgrade", {"names": ["curl"]}, NOTHING, ["install", "--only-upgrade", "--", "curl"]),
        ("pkg.apt.install", {"names": ["cowsay", "libc6:i386", "g++"]}, INSTALL, None),
        ("pkg.apt.remove", {"names": ["htop"]}, REMOVE_HTOP, ["remove", "--", "htop"]),
    ],
)
@scenario
async def test_simulated_first_then_the_same_line_as_a_job(lab, act, args, text, line):
    async with lab(answers=tried(text)) as it:
        line = line or ["install", "--", "cowsay", "libc6:i386", "g++"]
        job = (await it.verb(act, args))["job"]
        asked = [argv for argv in it.argvs() if argv != NAMES["argv"]]
        assert asked == [[*TRY, *line], [*APT, *line]]
        note = json.loads((it.core.jobs.folder / f"{job}.json").read_text())
        assert note["env"] == {"LC_ALL": "C", "DEBIAN_FRONTEND": "noninteractive", "NEEDRESTART_MODE": "l"}
        assert note["kind"] == act


@scenario
async def test_the_lists_are_fetched_as_a_job(lab):
    async with lab() as it:
        assert set(await it.verb("pkg.apt.refresh")) == {"job"}
        assert it.argvs() == [["apt-get", "update"]]


@pytest.mark.parametrize("act", APT_ACTS)
@scenario
async def test_a_change_that_would_take_the_link_with_it(lab, act):
    """Whatever he asked for: apt says that network-manager would go, so nothing runs."""
    async with lab(answers=tried(REMOVE_NM)) as it:
        error = await refused(it.verb(act, {"names": ["foo"]}), "refused")
        assert error.msg == "This app and the way to mercy need network-manager."
        assert runs(it) == []


@scenario
async def test_on_a_pc_that_removes_the_settings_too(lab):
    """APT::Get::Purge in apt's own settings: then the simulation says Purg for what goes."""
    async with lab(answers=tried(REMOVE_HTOP.replace("Remv", "Purg"))) as it:
        await it.verb("pkg.apt.remove", {"names": ["htop"]})
    async with lab(answers=tried(REMOVE_NM.replace("Remv", "Purg"))) as it:
        error = await refused(it.verb("pkg.apt.remove", {"names": ["foo"]}), "refused")
        assert "network-manager" in error.msg and runs(it) == []


@pytest.mark.parametrize("act", APT_ACTS)
@pytest.mark.parametrize(
    "text, rc",
    [
        (REMOVE_PYTHON, 100),  # as mercy answers `remove python3`: an error and no Remv line
        ("", 0),
        ("Remv htop [3.4.1]\n", 0),  # no summary: the answer was cut
        (REMOVE_NM.replace("Remv network-manager [", "Rem? network-manager ["), 0),  # seven go, six are named
        (REMOVE_HTOP.replace("1 to remove", "2 to remove"), 0),
    ],
)
@scenario
async def test_a_simulation_that_fails_or_cannot_be_read_refuses(lab, act, text, rc):
    async with lab(answers=tried(text, rc)) as it:
        error = await refused(it.verb(act, {"names": ["foo"]}), "refused")
        assert runs(it) == []
        if rc:
            assert "Unable to satisfy dependencies" in error.msg
    # a list that looks right does not help a simulation that ended with an error
    async with lab(answers=[NAMES, {"argv": TRY[:4], "rc": 100, "out": REMOVE_HTOP}]) as it:
        await refused(it.verb(act, {"names": ["htop"]}), "refused")
        assert runs(it) == []


@pytest.mark.parametrize(
    "name",
    ["htop-", "htop+", "python3.1", "lib.*", "^desktop", "htop=1.0", "htop/unstable", "/tmp/evil.deb", "./evil.deb"]
    + ["-o", "--allow-unauthenticated", "Htop", "htop ", "", "nosuch", "htop:i386-", "htop\nfoo", "h?op"],
)
@scenario
async def test_apt_gets_only_whole_names_that_it_knows(lab, name):
    """apt reads `x-` as remove x, a dot as a pattern over all packages, and a path as a package file."""
    async with lab(answers=tried(NOTHING)) as it:
        for act in APT_ACTS:
            await refused(it.verb(act, {"names": ["htop", name]}), "bad_args")
        assert [argv for argv in it.argvs() if argv != NAMES["argv"]] == []


@pytest.mark.parametrize("act", APT_ACTS)
@scenario
async def test_an_empty_choice_is_not_everything(lab, act):
    async with lab(answers=tried(UPGRADE)) as it:
        await refused(it.verb(act, {"names": []}), "bad_args")
        assert it.argvs() == []


@scenario
async def test_on_a_pc_whose_updates_are_only_listed(lab):
    async with lab(shared=True, switches={"updates": "list_only"}, answers=tried(UPGRADE)) as it:
        phone = await it.ready()
        for act, args in (
            ("pkg.apt.upgrade", {}),
            ("pkg.apt.install", {"names": ["htop"]}),
            ("pkg.snap.refresh", {}),
            ("pkg.snap.install", {"name": "htop"}),
            ("pkg.snap.remove", {"name": "htop"}),
            ("pkg.firmware.update", {"device": "a" * 40}),
        ):
            await refused(phone.act(act, args, seal=phone.seal(pin=PIN)), "refused")
        assert runs(it) == [argv for argv in it.argvs() if argv[0] == "busctl"]


@pytest.mark.parametrize(
    "act, args, argv",
    [
        ("pkg.snap.refresh", {}, ["snap", "refresh"]),
        ("pkg.snap.refresh", {"name": "firefox"}, ["snap", "refresh", "--", "firefox"]),
        ("pkg.snap.install", {"name": "htop"}, ["snap", "install", "--", "htop"]),
        ("pkg.snap.install", {"name": "code", "classic": True}, ["snap", "install", "--classic", "--", "code"]),
        ("pkg.snap.install", {"name": "htop", "classic": False}, ["snap", "install", "--", "htop"]),
        ("pkg.snap.remove", {"name": "gnome-46-2404"}, ["snap", "remove", "--", "gnome-46-2404"]),
    ],
)
@scenario
async def test_snaps(lab, act, args, argv):
    async with lab() as it:
        assert set(await it.verb(act, args)) == {"job"}
        assert it.argvs() == [argv]


@pytest.mark.parametrize("name", ["", "-x", "--dangerous", "./evil.snap", "/tmp/evil.snap", "Firefox", "a b", "a--b"])
@scenario
async def test_what_is_no_name_of_a_snap(lab, name):
    async with lab() as it:
        for act in ("pkg.snap.refresh", "pkg.snap.install", "pkg.snap.remove"):
            await refused(it.verb(act, {"name": name}), "bad_args")
        assert it.argvs() == []


@scenario
async def test_firmware(lab):
    device = "270cc74de90fd845bd7956e61af39c8188856abf"
    async with lab() as it:
        assert set(await it.verb("pkg.firmware.update", {"device": device})) == {"job"}
        assert it.argvs() == [
            ["fwupdmgr", "update", device, "-y", "--no-reboot-check", "--no-unreported-check", "--no-metadata-check"]
        ]
        for wrong in ("", "--force", "all", device[:-1], device.upper(), device + "\n"):
            await refused(it.verb("pkg.firmware.update", {"device": wrong}), "bad_args")
        assert len(it.argvs()) == 1
