"""sys.auto_updates: what apt takes from all of its files counts, not what stands in ours."""

import asyncio

import pytest

from vpc.root.verbs import settings
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401

ASK = ["apt-config", "dump", "APT::Periodic::Unattended-Upgrade"]


def says(value: str) -> list[dict]:
    return [{"argv": ASK, "out": f'APT::Periodic::Unattended-Upgrade "{value}";\n'}]


@pytest.fixture(autouse=True)
def periodic(tmp_path, monkeypatch):
    path = tmp_path / "20auto-upgrades"
    monkeypatch.setattr(settings, "PERIODIC", str(path))
    monkeypatch.setattr(settings, "UPGRADER", "/bin/sh")
    return path


@pytest.mark.parametrize("on, stays", [(True, "off"), (False, "on")])
@scenario
async def test_another_file_that_decides_is_not_passed_over(lab, on, stays):
    """apt reads the files by name and the last one counts: a 99local, for example. The switch would jump back."""
    async with lab(answers=says("0" if on else "1")) as it:
        error = await refused(it.verb("sys.auto_updates", {"on": on}), "failed")
        assert f"still {stays}" in error.msg and "/etc/apt/apt.conf.d" in error.msg
        it.answer(says("1" if on else "0"))
        assert await it.verb("sys.auto_updates", {"on": on}) is None
        assert it.argvs()[-1] == ASK


@scenario
async def test_as_apt_itself_reads_it(lab, periodic, monkeypatch):
    """The real apt-config, which reads the file of this test last. A line within a note changes nothing."""
    monkeypatch.setattr(settings, "EFFECTIVE", ["apt-config", "-c", str(periodic), *ASK[1:]])
    async with lab(record=False) as it:
        for on, value in ((False, "0"), (True, "1"), (False, "0")):
            await it.verb("sys.auto_updates", {"on": on})
            assert f'Unattended-Upgrade "{value}";' in periodic.read_text()
        note = '/*\nAPT::Periodic::Unattended-Upgrade "0";\n*/\n'
        periodic.write_text(note + 'APT::Periodic { Unattended-Upgrade "0"; };\n')
        await refused(it.verb("sys.auto_updates", {"on": True}), "failed")


@scenario
async def test_on_and_off_at_once_end_as_the_last_one_wanted(lab, periodic, monkeypatch):
    """Reading, writing and looking are one step: the first must not find the second one's answer."""
    monkeypatch.setattr(settings, "EFFECTIVE", ["apt-config", "-c", str(periodic), *ASK[1:]])
    async with lab(record=False) as it:
        done = await asyncio.gather(*(it.verb("sys.auto_updates", {"on": bool(n % 2)}) for n in range(6)))
        assert done == [None] * 6 and 'Unattended-Upgrade "1";' in periodic.read_text()
