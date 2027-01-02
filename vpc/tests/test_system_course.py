"""The ten minutes of processor load that the PC keeps for the curve of the overview, from a /proc/stat of the test's
own and a sleep that only moves it on."""
import asyncio

import pytest

from vpc.agent.system import course, sysfs


class Enough(Exception):
    pass


def test_the_pc_keeps_ten_minutes_of_processor_load_for_the_overview(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path))
    waited = []

    def stat(step):
        (tmp_path / "stat").write_text(f"cpu  {step * 25} 0 0 {step * 75} 0 0 0 0 0 0\n")

    async def sleep(seconds):
        waited.append(seconds)
        if len(waited) > course.ROOM + 5:
            raise Enough
        stat(len(waited))
    stat(0)
    with pytest.raises(Enough):
        asyncio.run(course.keep(sleep))
    assert set(waited) == {6} and course.read() == [25.0] * 100         # ten minutes; the older ones are dropped


def test_a_proc_that_cannot_be_read_leaves_a_gap_not_an_end(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path))
    looks = ["cpu  0 0 0 0 0 0 0 0 0 0\n", None, "cpu  1 0 0 1 0 0 0 0 0 0\n", "cpu  2 0 0 2 0 0 0 0 0 0\n"]

    def look():
        text = looks.pop(0)
        (tmp_path / "stat").unlink(missing_ok=True)
        if text:
            (tmp_path / "stat").write_text(text)

    async def sleep(seconds):
        if not looks:
            raise Enough
        look()
    look()
    with pytest.raises(Enough):
        asyncio.run(course.keep(sleep))
    assert course.read() == [50.0]
