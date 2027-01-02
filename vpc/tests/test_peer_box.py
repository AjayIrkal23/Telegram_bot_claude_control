"""The questions that another PC may put to this one's bot (contracts 27.4): twenty new ones from each PC in 24 hours,
told by their id, and apart from those 200 messages more about them. Counted when they come and kept over a restart:
the bot takes each at once, so a count of what still waits would never be reached."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from test_peer_ask import BOT, ask
from test_peer_ask import refused as answers_with
from test_peer_link_lab import B as BRAVO

from vpc.agent.areas import pcs as area
from vpc.agent.peerbox import Box
from vpc.common.pcs import Peer
from vpc.common.protocol import VpcError

B, C = "pc-b.example.org", "pc-c.example.org"


def item(number: int) -> dict:
    return {"op": "question", "args": {"chat": 1, "question": {"id": f"{number:08x}"}}}


@pytest.fixture
def made(tmp_path):
    """`now`, which a test moves, and a box that reads the same file each time: a restart of the agent."""
    now = [1_800_000_000.0]
    clock = SimpleNamespace(now=lambda: now[0], mono=lambda: now[0])
    return now, lambda: Box(SimpleNamespace(clock=clock, pc="alfa"), str(tmp_path / "forget.json"))


def refused(box: Box, number: int) -> None:
    with pytest.raises(VpcError, match="Too many questions"):
        box.question(B, item(number))


def test_twenty_questions_from_one_pc_in_a_day_however_many_messages_are_about_them(made):
    now, box = made

    async def run():
        first = box()
        for number in range(20):
            for _ in range(3):                  # the copy, "busy" and "done"
                first.question(B, item(number))
                assert await first.wait(0) == item(number)      # the bot has taken it
            now[0] += 60
        refused(first, 20)
        again = box()                                                       # a restart gives no twenty more
        refused(again, 20)
        again.done([], {"bravo"})                                           # nor does the list of the bot
        refused(again, 20)
        again.question(B, item(0))                                          # one that came already is no new one
        again.question(C, item(20))                                         # another PC has its own twenty
        now[0] += 86400 - 20 * 60 + 1                                       # a day after the first one
        again.question(B, item(20))
        refused(again, 21)                                                  # the second one is not a day old yet
    asyncio.run(run())


def test_an_id_of_another_form_is_refused_before_it_is_kept_or_counted():
    async def body(links, app):
        links.cards[BRAVO] = {"bot": {"id": 7}}
        for ident in (None, 12345678, ":asked", "0BADC0DE", "0badc0de0"):
            await answers_with(links.ops.answer(BRAVO, "question", {"chat": 1, "question": {"id": ident}}), "bad_args")
        assert await links.wait(0) is None and ":asked" not in links.box.forgotten
    ask(body)


def test_a_card_without_a_bot_does_not_hide_the_bot_that_the_list_knows():
    """An agent that has just started has not heard of its bot yet, and the card of then counts for five minutes."""
    async def body(links, app):
        asks = {"chat": 1, "question": {"id": "0badc0de"}}
        links.cards[BRAVO] = {"bot": None}
        assert await links.ops.answer(BRAVO, "question", asks) is True      # the list says 7, as this PC
        links.cards[BRAVO] = {"bot": {"id": 8}}                             # what it says itself counts first
        await answers_with(links.ops.answer(BRAVO, "question", asks), "refused")
        links.cards[C] = {"bot": None}                                      # nobody knows which bot it has
        await answers_with(links.ops.answer(C, "question", asks), "refused")
        links.cards[BRAVO] = {"bot": None}
        for own in (8, None):
            links.bot_state({**BOT, "id": own})
            await answers_with(links.ops.answer(BRAVO, "question", asks), "refused")
    ask(body)


def test_a_pc_that_was_taken_off_or_had_another_bot_asks_nothing_whatever_its_card_says():
    """Its link lives for a moment longer, and the card of before is still there."""
    async def body(links, app):
        asks = {"chat": 1, "question": {"id": "0badc0de"}}
        says = ({"bot": {"id": 7}}, {"bot": None}, {})
        links.listed = lambda: []
        for card in says:
            links.cards[BRAVO] = card
            await answers_with(links.ops.answer(BRAVO, "question", asks), "refused")
        links.listed = lambda: [Peer(BRAVO, "bravo", "linux", False, "mine", "R", 8)]
        for card in says[1:]:                                               # the list knows its bot: not this one
            links.cards[BRAVO] = card
            await answers_with(links.ops.answer(BRAVO, "question", asks), "refused")
        assert await links.wait(0) is None                                  # and nothing was kept for the bot
    ask(body)


def test_your_pcs_names_the_bot_of_a_pc_whose_agent_has_just_started():
    """New token ticks the PCs whose `bot.id` is that of the token (27.6), and the card of a start counts for five minutes."""
    async def body(links, app):
        app.root.answers["peer_state"], app.config["release_dir"] = {}, app.state_dir

        async def bots() -> list:
            return [(row["bot"], row["old_token"]) for row in (await area.read(SimpleNamespace(app=app), {}))["peers"]]
        assert await bots() == [(None, False), (None, False)]               # no card yet: nothing is said of it
        links.cards[BRAVO] = links.cards[C] = {"bot": None}
        assert await bots() == [({"id": 7, "username": None, "state": "none"}, False), (None, False)]
        for said, old in (({"id": 8, "username": "other_bot", "state": "ok"}, False),      # what it says itself counts first
                          ({"id": 7, "username": "helper_bot", "state": "token"}, True)):
            links.cards[BRAVO] = {"bot": said}
            assert (await bots())[0] == (said, old)
    ask(body)


def test_the_messages_about_a_question_have_a_limit_of_their_own_and_the_count_stays_small(made, tmp_path):
    now, box = made
    first = box()
    for _ in range(201):
        first.question(B, item(0))
    refused(first, 0)
    refused(box(), 0)
    for number in range(1, 20):                 # new questions still come
        first.question(B, item(number))
    refused(first, 20)
    assert len(json.loads((tmp_path / "forget.json").read_text())[":asked"][B]) == 220
    now[0] += 86401
    first.question(B, item(0))
    assert len(json.loads((tmp_path / "forget.json").read_text())[":asked"][B]) == 1
