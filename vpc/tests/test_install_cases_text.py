"""The setup answered in a terminal: the harness answers what is asked, once each, and tells when it went silent."""
import asyncio
import importlib

case = importlib.import_module("vpc.tests.machines.cases.setup_text")

ASKING = ('printf "Name: "; read name; printf "open start=setup-abc-1\\nInstall? y/N, or the number of a part to '
          'change it: "; read yes; echo "got $name $yes"; exit 3')


def test_what_is_asked_is_answered_and_the_link_is_told_once():
    words = []

    async def start(word):
        words.append(word)
    asked = [(r"(^|\n)Name:\s*$", "benchbox"), (r"Install\? y/N, or the number[^\n]*:\s*$", "y")]
    code, said = asyncio.run(case.converse(["sh", "-c", ASKING], asked, start))
    assert code == 3 and words == ["setup-abc-1"] and "got benchbox y" in said, said


def test_a_setup_that_says_nothing_any_more_is_not_waited_for(monkeypatch):
    monkeypatch.setattr(case, "SILENCE", 0.3)
    code, said = asyncio.run(case.converse(["sh", "-c", "echo hello; exec sleep 30"], [], None))
    assert code is None and "hello" in said
