"""When `--golive` is refused before its first step (contracts 28.6), and that this never blocks a way back."""
import pytest
from installfakes import answers
from test_install_golive import broken_at, pc  # noqa: F401 - `pc` is a fixture
from test_install_truth import FACTS, PC

from vpc.install.answering import Refused
from vpc.install.setup import Setup


@pytest.mark.parametrize("enabled, running", [(False, False), (True, False)])
def test_golive_without_a_running_root_service_is_refused_before_the_first_step(pc, tmp_path,  # noqa: F811
                                                                              enabled, running):
    for folder, on in (("enabled", enabled), ("active", running)):
        if not on:
            (pc.state / folder / "vpc-root").unlink()
    before = pc.tree(), pc.units()
    command = "sudo systemctl enable --now vpc-root$"
    with pytest.raises(ValueError, match=command):
        pc.go("golive")
    setup = Setup(pc.release, root=pc.root, run=pc.says, look=lambda: FACTS.facts(pc.root, pc.says),
                  sock=str(tmp_path / "no.sock"))
    setup.choose("golive")
    with pytest.raises(Refused, match=command):
        setup.plan({})
    assert (pc.tree(), pc.units()) == before


def test_a_broken_golive_goes_back_also_when_the_root_service_was_switched_off_since(pc):  # noqa: F811
    assert broken_at(pc, 8, False)
    (pc.state / "active/vpc-root").unlink()
    (pc.state / "enabled/vpc-root").unlink()
    assert pc.go("golive", resume="back").put_back


def test_a_pc_without_an_address_is_not_said_to_be_public(tmp_path, monkeypatch):
    pc = PC(tmp_path, monkeypatch)  # noqa: F811
    told = {key: value for key, value in answers(server={"no_address": True}).items()
            if key not in ("front", "pin", "login")}
    assert pc.go("new", told).ok
    before = pc.tree()
    with pytest.raises(ValueError, match="^girni has no address to make public and has the bot of this program. "
                                         "Nothing was changed.$"):
        pc.go("golive")
    assert pc.tree() == before
