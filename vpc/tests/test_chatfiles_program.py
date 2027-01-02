"""The bot's own program that sends files for the agent (contracts 21, 22.5): what it is given, when it is ended, and what
he and the log hear when it does not answer."""
import asyncio
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_agent_core_world import eventually
from test_chatfiles_world import here  # noqa: F401

from vpc.agent import chatsend, env
from vpc.agent.context import VpcError
from vpc.tests.test_chatfiles_api import TOKEN


async def mark(w, folder: str, *names: str) -> None:
    for row in (await w.find(*folder.split("/")))["rows"]:
        if row["name"] in names:
            await w.ask("mark", id=row["id"])


def test_it_gets_the_token_and_nothing_else_of_the_agent(tmp_path, monkeypatch):
    """An address in the settings counts in tests only: the token stands in every request to it."""
    (tmp_path / "bot.env").write_text(f"TELEGRAM_BOT_TOKEN={TOKEN}\nALLOWED_USER_IDS=1\nDENY_TEXT=x\n")
    ctx = SimpleNamespace(pc="mercy", config={"bot": {"env": str(tmp_path / "bot.env")}, "bot_api": "http://elsewhere"})
    monkeypatch.setenv("SOME_KEY", "secret")
    monkeypatch.setenv("TELEGRAM_API", "http://elsewhere")
    monkeypatch.delenv("VPC_TEST", raising=False)
    argv, given = chatsend.program(ctx)
    assert set(given) - set(chatsend.HANDED_ON) == {"TELEGRAM_BOT_TOKEN", "ALLOWED_USER_IDS", "PC_NAME"}
    assert Path(argv[-1]).name == "agent.py" and Path(argv[-1]).is_file() and TOKEN not in " ".join(argv)
    monkeypatch.setenv("VPC_TEST", "1")
    assert chatsend.program(ctx)[1]["TELEGRAM_API"] == "http://elsewhere"


@pytest.mark.parametrize("end", ["no", "taken_back"])
def test_the_program_is_gone_when_the_yes_is_over(here, monkeypatch, end):
    """An answer to the chat is not enough: a program that goes on would still hand the file over."""
    async def work(w):
        started, real = [], env.start

        async def start(*args, **more):
            started.append(await real(*args, **more))
            return started[-1]
        monkeypatch.setattr(env, "start", start)
        w.yes()
        await mark(w, "Downloads", "report.pdf")
        w.api.next = ["slow"]
        sending = asyncio.ensure_future(w.ask("send", chat=1))
        await eventually(lambda: w.api.asked)
        [program] = started
        assert Path(f"/proc/{program.pid}").exists()
        getattr(w, end)()
        assert (await asyncio.wait_for(sending, 5))["sent"] == 0
        assert not Path(f"/proc/{program.pid}").exists()
    here(work)


def test_what_he_has_stopped_does_not_go_on_with_his_next_yes(here, monkeypatch):
    """The second album was still waiting when he took the yes back. A new yes is not for it."""
    async def work(w):
        for i in range(12):
            (w.home / f"CODE/api/n{i:02}.txt").write_text("x")
        w.yes()
        page = await w.find("CODE", "api")
        for number in (0, 1):
            for row in (await w.ask("open", id=page["id"], page=number))["rows"]:
                await w.ask("mark", id=row["id"])
        real = chatsend.while_allowed

        async def stopped(still, work):
            try:
                return await real(still, work)
            finally:
                w.yes()                         # before the agent asks for the next message
        monkeypatch.setattr(chatsend, "while_allowed", stopped)
        w.api.next = ["slow"]
        sending = asyncio.ensure_future(w.ask("send", chat=1))
        await eventually(lambda: w.api.asked)
        w.taken_back()
        answer = await asyncio.wait_for(sending, 5)
        assert (answer["sent"], len(answer["failed"]), answer["why"]) == (0, 12, chatsend.OVER)
        assert w.api.asked == ["sendMediaGroup"]
    here(work)


def test_a_line_that_is_too_slow_is_said_in_his_words(here, monkeypatch):
    async def work(w):
        async def slow(argv, stdin, timeout, env):
            raise VpcError("timeout", f"{os.path.basename(argv[0])} did not answer within {timeout:g} s.")
        monkeypatch.setattr(chatsend, "run", slow)
        w.yes()
        await mark(w, "Downloads", "report.pdf")
        why = (await w.ask("send", chat=1))["why"]
        assert "python" not in why and "Telegram" in why and "11 minutes" in why, why
    here(work)


def test_a_program_that_ends_without_an_answer_leaves_its_reason_in_the_log(here, monkeypatch, caplog):
    async def work(w):
        async def broken(argv, stdin, timeout, env):
            return 1, "", f"Traceback\n  x\nModuleNotFoundError: No module named 'vpc' {env['TELEGRAM_BOT_TOKEN']}\n"
        monkeypatch.setattr(chatsend, "run", broken)
        w.yes()
        await mark(w, "Downloads", "report.pdf")
        assert (await w.ask("send", chat=1))["why"] == "The program of the bot gave no answer."
        assert "ModuleNotFoundError" in caplog.text and TOKEN not in caplog.text
    here(work)
