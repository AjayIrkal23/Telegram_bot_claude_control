"""For every test: a tmux server and a saved panel of its own, and two PCs that answer from a table."""
import os

import pytest

# Before anything imports `sessions`: so no test can come back to the real `claude-rc`, not even with monkeypatch.undo(), and the
# programs that a test starts get it too. Ending that server would end every live Claude session.
SOCKET = os.environ["CLAUDE_RC_SOCKET"] = f"claude-rc-test-{os.getpid()}"

import panel  # noqa: E402
import session_ui  # noqa: E402
import ui  # noqa: E402
from fakechat import FRESH, INFO, FakePc  # noqa: E402
from leftovers import end_server, guard, release  # noqa: E402
from pcs import PCS  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def nothing_stays():
    """Also when the run is killed, and its fixtures never come to their end."""
    guarding = guard(SOCKET)
    yield
    release(guarding)


@pytest.fixture(autouse=True)
def own_world(monkeypatch, tmp_path_factory):
    """Never the live bot's saved panel, and no program of a test after it, also when it failed."""
    monkeypatch.setattr(panel, "STATE", tmp_path_factory.mktemp("panel") / "panel.json")
    monkeypatch.setattr(panel, "KEYBOARD_LINGER", 0)
    session_ui.OPENING.clear()
    session_ui.STARTING.clear()
    session_ui.STOPPING.clear()
    yield
    end_server(SOCKET)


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
