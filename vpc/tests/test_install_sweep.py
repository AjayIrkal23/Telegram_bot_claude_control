"""The core of the sweep of the setup: the power goes right after each step that brings a unit, the programs or the
packages, or that enables or stops a service; the PC boots, and the way back (of a removal: the rest of it) has to leave
the PC as the run found it. On the PC of test_install_truth.py, whose systemctl tells the truth."""
import pytest
from test_install_truth import PC, Cut, runner

KEPT =("var/lib/vpc", "var/log/vpc", "home/u/.local/state/vpc")             # what a setup may leave for the next one


def _set_up(pc):
    assert pc.go("new").ok


def _switched_off(pc):
    _set_up(pc)
    pc.by_hand(False)


def _newer(pc):
    _switched_off(pc)
    pc.release = pc.make_release("2026-12-26.1", "two")


def _his_unit_in_place(pc):
    pc.dead_setup()                             # the new bot did not live
    pc.by_hand(False)                           # and then he switched his old one off


def _state(pc) -> tuple:
    files = {name: found for name, found in pc.tree().items() if not name.startswith(KEPT)}
    return pc.units(), pc.system()["pkg"], files


def _cut_after(pc, kind: str, number: int) -> bool:
    """False when the run has fewer such steps than that, so it got through."""
    real, seen = runner.perform, []

    def broken(ctx, do, told=lambda line: None):
        real(ctx, do, told)
        if do.call in ("apt", "swap", "unit", "user_unit") or do.args.get("do") in ("enable", "stop"):
            seen.append(do.say)
            if len(seen) == number:
                raise Cut(do.say)

    pc.monkeypatch.setattr(runner, "perform", broken)
    try:
        pc.go(kind)
    except Cut as cut:
        pc.boot()
        return str(cut)
    finally:
        pc.monkeypatch.setattr(runner, "perform", real)
    return ""


@pytest.mark.parametrize("kind, old, before", [
    ("new", None, None), ("new", (True, True), None), ("change:name", None, _switched_off), ("update", None, _newer),
    ("remove", (True, True), _his_unit_in_place),
])
def test_a_run_that_the_power_cuts_leaves_the_pc_as_it_found_it(tmp_path, monkeypatch, kind, old, before):
    faults = []
    for number in range(1, 60):
        pc = PC(tmp_path / str(number), monkeypatch, old=old)
        if before:
            before(pc)
        had = _state(pc)
        cut = _cut_after(pc, kind, number)
        if not cut:
            break
        result = pc.go(kind, resume="on" if kind == "remove" else "back")
        if kind == "remove":                            # it only goes on: his bot stays, everything of ours goes
            had = [had[0][0], "- disabled stopped", "- disabled stopped"]
            found, done = pc.units(), result.ok
        else:
            found, done = _state(pc), result.put_back
        if not done or found != had:
            faults.append((cut, done, found if kind == "remove" else [
                what for what, was, now in zip(("units", "packages", "files"), had, found) if was != now], pc.units()))
    assert number > 1 and not faults, faults
