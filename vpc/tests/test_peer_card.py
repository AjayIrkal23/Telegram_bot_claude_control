"""The figures on the card that another PC gets (contracts 27.4), with the stand-ins of `test_peer_ask.py`."""
from test_peer_ask import ask, nothing_of_this_pc  # noqa: F401 - the second one is its autouse fixture
from test_peer_link_lab import B

from vpc.agent.system import sysfs


def test_the_card_counts_memory_as_the_own_pc_does_and_not_the_disk(monkeypatch, tmp_path):
    """The first page words both as "X of Y GB free"; `agent.info` of the own PC sends memory, rounded."""
    (tmp_path / "meminfo").write_text("MemTotal: 32650000 kB\nMemFree: 1000000 kB\nMemAvailable: 20500000 kB\n")
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path))

    async def body(links, app):
        card = await links.ops.answer(B, "card", {})
        assert (card["free_gb"], card["total_gb"]) == (20, 31)
    ask(body)
