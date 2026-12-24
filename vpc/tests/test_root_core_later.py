"""A way back that has failed, and what he did afterwards: it is tried once more at the next start, only the steps that
failed, and never over something newer (contracts 7, after the security review)."""

import pytest

from vpc.common.protocol import VpcError
from vpc.root import runner, undo
from vpc.tests.fixtures.rootback import OLD_A, OLD_B, RELOAD, change, failed, files, notes, start_again
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import states


@pytest.fixture(autouse=True)
def at_once(monkeypatch):
    monkeypatch.setattr(undo, "PAUSE", 0)


@pytest.fixture
def broken(monkeypatch) -> set[str]:
    """Files are put back for real here; those named in this set cannot be written now."""
    names, real = set(), runner.Runner.restore

    def restore(self, path, b64, mode):
        if path in names:
            raise OSError(5, "Input/output error")
        before, self.record = self.record, False
        try:
            real(self, path, b64, mode)
        finally:
            self.record = before

    monkeypatch.setattr(runner.Runner, "restore", restore)
    return names


@scenario
async def test_what_went_back_well_is_not_done_again_over_newer_rules(lab, broken, tmp_path):
    rules = tmp_path / "user.rules"
    async with lab() as it:
        phone = await it.ready()
        await failed(it, phone, {"files": files("rules of monday", rules), "run": [RELOAD]}, [RELOAD])
        assert rules.read_text() == "rules of monday"
        assert notes(it) == [{"files": {}, "run": [RELOAD]}]  # the file is back; only loading it failed
        rules.write_text("rules of friday")
        assert await start_again(it) == [RELOAD]
        assert rules.read_text() == "rules of friday"


@scenario
async def test_a_file_that_is_not_back_is_put_back_at_the_start_and_loaded(lab, broken, tmp_path):
    rules, hosts = tmp_path / "user.rules", tmp_path / "hosts"
    for path in (rules, hosts):
        path.write_text("tried")
    async with lab() as it:
        phone = await it.ready()
        broken.add(str(rules))
        await failed(it, phone, {"files": files("before", hosts, rules), "run": [RELOAD]}, [])
        assert (hosts.read_text(), rules.read_text()) == ("before", "tried")
        broken.clear()
        hosts.write_text("newer")
        assert await start_again(it) == [RELOAD]
        assert (hosts.read_text(), rules.read_text()) == ("newer", "before")


@scenario
async def test_a_file_that_somebody_wrote_since_is_left_alone(lab, broken, tmp_path):
    """By hand at the PC, where no change of ours tells of it."""
    rules = tmp_path / "user.rules"
    rules.write_text("tried")
    async with lab() as it:
        phone = await it.ready()
        broken.add(str(rules))
        await failed(it, phone, {"files": files("before", rules)}, [])
        await it.settle(lambda: "could not be put back" in it.telegram.texts()[-1])
        broken.clear()
        rules.write_text("by hand")
        told = len(it.telegram.texts())
        assert await start_again(it) == [] and rules.read_text() == "by hand"
        assert len(it.telegram.texts()) == told  # nothing went back, so nothing says so


@scenario
async def test_a_newer_change_of_one_file_drops_only_that_file(lab, broken, tmp_path):
    one, two = tmp_path / "one", tmp_path / "two"
    for path in (one, two):
        path.write_text("tried")
    async with lab() as it:
        phone = await it.ready()
        broken.update((str(one), str(two)))
        await failed(it, phone, {"files": files("before", one, two)}, [])
        broken.clear()
        await change(it, phone, {"files": files("tried", one)}, keep=True)
        assert [list(note["files"]) for note in notes(it)] == [[str(two)]]
        await start_again(it)
        assert (one.read_text(), two.read_text()) == ("tried", "before")


@scenario
async def test_the_point_of_networkmanager_is_used_once(lab):
    """It would take the port back to days ago, and NetworkManager ends it by itself after 90 s."""
    point = ["busctl", "call", *undo.NM, "CheckpointRollback"]
    async with lab() as it:
        phone = await it.ready()
        await failed(it, phone, {"run": [OLD_A]}, [point, OLD_A], ("wlan0",))
        assert await start_again(it) == [OLD_A]
        await failed(it, await it.ready("two"), {}, [point], ("wlan0",))
        assert notes(it) == []  # nothing is left that could be tried


@scenario
async def test_notes_that_cannot_be_written_anew_go(lab, broken, tmp_path, monkeypatch):
    """The old ones say `armed`: at the next start all of it would go over whatever is newer."""
    async with lab() as it:
        phone = await it.ready()
        made = await change(it, phone, {"files": files("before", tmp_path / "x"), "run": [RELOAD]})
        it.answer([{"argv": RELOAD, "rc": 1, "err": "busy"}])

        def full(path, data):
            if "pending" in path.name:
                raise VpcError("failed", "The disk is full.")

        with monkeypatch.context() as m:
            m.setattr(undo.store, "write", full)
            await undo_by_the_timer(it, made)
            assert len(notes(it)) == 1  # it cannot tell him, so vpc-root has to see that something is left to do
            await phone.act("change.undo_root", {"id": made})
        assert states(it)[-1] == "failed" and notes(it) == []


async def undo_by_the_timer(it, made: str) -> None:
    folder = it.core.config.state_dir
    with undo.lock(folder):
        assert undo.perform(undo.pending(folder, made), it.core.runner)["state"] == "failed"


@scenario
async def test_a_change_that_was_cut_goes_back_before_older_ones_are_tried_again(lab):
    async with lab() as it:
        phone = await it.ready()
        await failed(it, phone, {"run": [OLD_B]}, [OLD_B])
        await change(it, phone, {"run": [OLD_A]})
        assert await start_again(it) == [OLD_A, OLD_B]
