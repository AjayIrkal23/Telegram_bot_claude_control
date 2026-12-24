"""The agent with a bot, a home folder and his yes, for the tests of files in the chat. No tests in here."""
import asyncio
import json
import secrets
from pathlib import Path

import pytest
from test_agent_core_chat import chat
from test_agent_core_world import World

import chatfiles
from vpc.agent.areas import chatfiles as area
from vpc.tests.test_chatfiles_api import TOKEN, FakeApi


class Here(World):
    """The agent with a home folder, a bot and a yes that the test gives and takes."""

    def __init__(self, home: Path, api, **config):
        super().__init__(areas={"chatfiles": area}, **{"bot": {"env": str(home / "bot.env")}, "bot_api": api.url,
                                                       "projects_roots": [str(home / "CODE")]} | config)
        self.home, self.api, self.locks = home, api, "one"
        self.root.answers["read"] = lambda message: {
            "until": self.until, "word": self.until and self.word, "locks": self.locks}
        self.until, self.word = None, None

    def yes(self):
        self.until, self.word = 1766500000, secrets.token_hex(4)

    def no(self):
        """Lock everything."""
        self.until, self.locks = None, secrets.token_hex(4)

    def taken_back(self):
        """vpc.chat.close."""
        self.until = None

    async def ask(self, do: str, **more) -> dict:
        answer = await chat(self, "chat_files", do=do, **more)
        assert TOKEN not in json.dumps(answer) and str(self.home) not in json.dumps(answer), answer
        return answer.get("ok") or answer

    async def find(self, *names: str) -> dict:
        """Goes from the places down through these folders -> the last page."""
        page = await self.ask("open")
        for name in names:
            page = await self.ask("open", id=next(row["id"] for row in page["rows"] if row["name"] == name))
        return page

    def used(self) -> list:
        return [line["detail"]["args"] for line in self.root.lines() if line["detail"].get("act") == "files.to_chat"]


@pytest.fixture
def here(monkeypatch, tmp_path):
    """here(work): runs `work(w)` in such a world."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("VPC_TEST", "1")
    monkeypatch.setattr(chatfiles, "ALLOWED", tmp_path / "no-such-file")
    monkeypatch.setattr(chatfiles, "BOOK", tmp_path / ".cache/went.json")
    for name in ("Downloads/deep", "CODE/api", ".ssh"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "bot.env").write_text(f"TELEGRAM_BOT_TOKEN={TOKEN}\nALLOWED_USER_IDS=1\nDENY_TEXT=x\n")
    (tmp_path / ".ssh/id").write_text("private")
    (tmp_path / "Downloads/report.pdf").write_bytes(b"%PDF" * 100)
    (tmp_path / "Downloads/.hidden").write_text("x")
    (tmp_path / "Downloads/link").symlink_to(tmp_path / ".ssh/id")
    (tmp_path / "Downloads/linked").symlink_to(tmp_path / ".ssh")
    api = FakeApi()

    def run(work, **config):
        async def inside():
            async with Here(tmp_path, api, **config) as world:
                await work(world)
        asyncio.run(asyncio.wait_for(inside(), 60))
    yield run
    api.close()
