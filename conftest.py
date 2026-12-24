"""For every test: a tmux server and a saved panel of its own, and two PCs that answer from a table."""
import os
import subprocess

import pytest

import panel
import session_ui
import sessions
import ui
from fakechat import FRESH, INFO, FakePc
from pcs import PCS


@pytest.fixture(autouse=True)
def own_world(monkeypatch, tmp_path_factory):
    """Never the real `claude-rc` (its kill-server would end every live Claude session) nor the live bot's saved panel."""
    monkeypatch.setattr(sessions, "SOCKET", f"claude-rc-test-{os.getpid()}")
    monkeypatch.setattr(panel, "STATE", tmp_path_factory.mktemp("panel") / "panel.json")
    monkeypatch.setattr(panel, "KEYBOARD_LINGER", 0)
    session_ui.OPENING.clear()
    session_ui.STARTING.clear()
    session_ui.STOPPING.clear()
    yield
    subprocess.run(["tmux", "-L", sessions.SOCKET, "kill-server"], capture_output=True)


@pytest.fixture
def two(monkeypatch):
    """mercy (here) and girni in place of the real list; he is user 1."""
    monkeypatch.setattr(ui, "ALLOWED", {1})
    before = PCS[:]
    PCS[:] = [FakePc(0, "mercy", True, info=INFO), FakePc(1, "girni", False, info=FRESH)]
    yield PCS
    PCS[:] = before


@pytest.fixture
def mine(monkeypatch):
    """The one real PC that the tests run on; he is user 1."""
    monkeypatch.setattr(ui, "ALLOWED", {1})
    return PCS[0]
