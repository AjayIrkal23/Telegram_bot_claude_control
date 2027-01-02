"""For every test: a tmux server, a saved panel and a list of PCs of its own, and two PCs that answer from a table."""
import os

import pytest

# Before anything imports `sessions`: so no test can come back to the real `claude-rc`, not even with monkeypatch.undo(), and the
# programs that a test starts get it too. Ending that server would end every live Claude session.
SOCKET = os.environ["CLAUDE_RC_SOCKET"] = f"claude-rc-test-{os.getpid()}"

import agent  # noqa: E402
import book  # noqa: E402
import menu  # noqa: E402
import panel  # noqa: E402
import session_ui  # noqa: E402
import sweep  # noqa: E402
import ui  # noqa: E402
import vpc_calls  # noqa: E402
import vpc_menu  # noqa: E402
import vpc_ui  # noqa: E402
from fakechat import FRESH, INFO, FakePc, stand  # noqa: E402
from leftovers import end_server, guard, release  # noqa: E402
from marks import MARKS  # noqa: E402
from pcs import PCS  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def nothing_stays():
    """Also when the run is killed, and its fixtures never come to their end."""
    guarding = guard(SOCKET)
    yield
    release(guarding)


@pytest.fixture(autouse=True)
def own_world(monkeypatch, tmp_path_factory):
    """Never the live bot's saved panel, settings or agent, and no program of a test after it, also when it failed. The same bot on a PC
    with and without Docketrun Assist: no test sees whether this one has it."""
    own = tmp_path_factory.mktemp("panel")
    monkeypatch.setattr(panel, "STATE", own / "panel.json")
    monkeypatch.setattr(panel, "PAUSE", 0)
    monkeypatch.setattr(sweep, "KEYBOARD_LINGER", 0)
    monkeypatch.setattr(agent, "AGENT_JSON", own / "agent.json")
    monkeypatch.setattr(book, "BOOK", None)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(own))
    monkeypatch.setenv("BOT_ENV", str(own / "bot.env"))

    async def nothing_new(bot, owner, force=False):
        return True

    monkeypatch.setattr(PCS, "refresh", nothing_new)     # nor a list that Telegram keeps: test_board has one of its own
    session_ui.OPENING.clear()
    session_ui.STARTING.clear()
    session_ui.STOPPING.clear()
    vpc_ui.TESTING.clear()
    vpc_calls.CHANGING.clear()
    vpc_menu.SHOWN.clear()
    menu.TAKEN.clear()
    MARKS.kept.clear()
    yield
    end_server(SOCKET)


@pytest.fixture
def two(monkeypatch):
    """mercy, which the bot runs on, and girni; he is user 1."""
    monkeypatch.setattr(ui, "ALLOWED", {1})
    found = [FakePc(0, "mercy", True, info=INFO), FakePc(1, "girni", False, info=FRESH)]
    stand(monkeypatch, *found)
    return found


@pytest.fixture
def mine(monkeypatch):
    """The one real PC that the tests run on; he is user 1."""
    monkeypatch.setattr(ui, "ALLOWED", {1})
    return PCS.me
