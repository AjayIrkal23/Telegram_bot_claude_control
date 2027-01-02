"""The bot's own fixtures for the tests of the chat's look. A run of vpc/tests in the venv of the app skips this folder."""
import importlib.util
import sys
from pathlib import Path

import pytest

pytest.importorskip("telegram")

BOT = Path(__file__).resolve().parents[3]
# By its file: it is a conftest.py too, and its first line keeps every test off the real tmux server.
spec = importlib.util.spec_from_file_location("bot_conftest", BOT / "conftest.py")
bot_conftest = sys.modules["bot_conftest"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot_conftest)
nothing_stays = bot_conftest.nothing_stays
own_world = bot_conftest.own_world
