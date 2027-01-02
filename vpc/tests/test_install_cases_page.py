"""The proof of `setup.page` on a made-up end page, without a machine. The run of every case against a PC that answers
nothing (test_install_cases.py) never gets there: the way through the pages fails first."""
import asyncio
from types import SimpleNamespace

import pytest

from vpc.tests.machines import case, pageflow
from vpc.tests.machines.cases import setup as cases

# as fakes/pagereader.py read the end page on 22.04-x11, without what stands below the list
LINES = ("The bot answers.", "The root service runs.", "The service of your user runs.", "Your server lets this PC in.",
         "The address has a certificate.", "The app opens.", "The screen can be shown.")
END = ("benchbox is set up. " + " ".join(f"{one} , works" for one in LINES)
       + " Connect your phone. , waits for you On your phone: open @fake_bot, tap Assist, then Scan QR.")


@pytest.fixture
def proof(tmp_path, monkeypatch):
    async def asked_of_the_machine(*_):
        return None
    monkeypatch.setattr(cases, "no_secret_shows", asked_of_the_machine)
    world = case.World(SimpleNamespace(), None, None, tmp_path)
    menu = {"buttons": ["Check everything", "Remove", "Close"]}
    return lambda end: asyncio.run(cases.CASES["setup.page"].proof(world, (list(pageflow.ASKED), {"text": end}, menu)))


def test_the_end_page_of_a_good_setup_passes(proof):
    proof(END)


@pytest.mark.parametrize("line", LINES)
def test_a_line_that_does_not_work_fails_the_case(proof, line):
    with pytest.raises(AssertionError):
        proof(END.replace(f"{line} , works", f"{line} , does not work"))


@pytest.mark.parametrize("line", LINES)
def test_a_line_that_is_not_listed_fails_the_case(proof, line):
    with pytest.raises(AssertionError):
        proof(END.replace(f"{line} , works ", ""))
