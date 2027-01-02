"""All of it is skipped without VPC_REAL=1. A run ends with what this PC showed and with what never ran on a real PC."""
import asyncio
import os
import tempfile
from pathlib import Path

import pytest

from vpc.agent.areas import Areas
from vpc.agent.context import local_ctx
from vpc.tests.real import book

HERE = Path(__file__).resolve().parent


def real() -> bool:
    return os.environ.get("VPC_REAL") == "1"


def pytest_collection_modifyitems(config, items):
    if real():
        return
    for item in items:
        if HERE in Path(str(item.fspath)).parents:
            item.add_marker(pytest.mark.skip(reason="runs only on a real PC, with VPC_REAL=1"))


def pytest_terminal_summary(terminalreporter):
    if not real():
        return
    terminalreporter.section("what this PC showed")
    for line in book.said:
        terminalreporter.write_line(line)
    terminalreporter.section("the rest is named")
    for line in book.never_run():
        terminalreporter.write_line(line)


class PC:
    """This PC through the real areas of the agent, as `local_ctx` gives them: no browser, nothing installed."""

    def __init__(self, state: str):
        self.loop = asyncio.new_event_loop()
        self.areas = Areas()
        self.ctx = local_ctx({"pc": book.column() or "this PC", "host": "localhost", "state_dir": state})
        self.ctx.app.areas = self.areas

    def run(self, awaitable, seconds: float = 30):
        return self.loop.run_until_complete(asyncio.wait_for(awaitable, seconds))


@pytest.fixture(scope="session")
def pc():
    with tempfile.TemporaryDirectory(prefix="vpcr-") as state:
        made = PC(state)
        yield made
        made.run(made.areas.teardown(made.ctx.app), 60)
        made.loop.close()
