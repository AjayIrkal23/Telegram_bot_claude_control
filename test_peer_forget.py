"""The `forget` that the app hands out by a name, when another PC has that name by now (contracts 26.5, 27.8): it is about the removed one, also long
after the mark of that one has left the list. With the PCs of test_board_same_name.py, each with the real mailbox of its agent."""
import asyncio
from types import SimpleNamespace

import pytest

import board
import peerway
from fakepcs import three
from test_board_same_name import OWNER, Machine, joined, line, quick, take_off  # noqa: F401

MONTH = 31 * 86400                          # a mark stays 30 days


async def minutes(*machines) -> None:
    for _ in range(3):
        for machine in machines:
            await machine.minute()


def stays(tg, anew) -> None:
    assert "gone" not in line(tg, "22222222") and not anew.pcs.off


@pytest.mark.parametrize("way", ["app", "chat", "chat of the new one"])
def test_taking_the_old_pc_off_leaves_the_new_one_of_its_name(quick, way):
    async def test(world, tg):
        girni, old, _ = await joined(world)
        world.clock.at += 3600                              # mercy breaks; Ubuntu is set up anew there while its old line stands
        anew = Machine(world, "mercy", "22222222")
        await anew.minute()
        await girni.minute()
        asker = anew if way == "chat of the new one" else girni
        world.here = asker
        if way != "app":                                    # `xf`: the list first, by id, then the app of the PC that draws it
            assert await board.forget(world.bot, OWNER, old.pcs.me.id)
        assert await peerway.forget("mercy")
        await minutes(girni, anew)
        assert "gone" in line(tg, "11111111")
        stays(tg, anew)
        assert "mercy" in asker.box.forgotten               # the app still holds the name, and hands it out again
        world.clock.at += MONTH
        await minutes(girni, anew)
        assert not any(row["command"] == "pc_11111111" for row in tg.commands[(f"chat:{OWNER}", "eo")])
        stays(tg, anew)
        world.here = girni                                  # asked once more: that is about the PC that has the name now
        assert await peerway.forget("mercy")
        await minutes(girni, anew)
        assert "gone" in line(tg, "22222222") and anew.pcs.off

    quick(test)


def test_a_forget_waits_while_the_marks_cannot_be_read_and_goes_on_when_the_list_is_refused(monkeypatch):
    answers, taken = [None, board.Refused("the list is refused")], []

    async def raw(bot, owner):
        if isinstance(answer := answers.pop(0), board.Refused):
            raise answer
        return answer

    async def forget(bot, owner, ident):
        taken.append(ident)
        return True

    monkeypatch.setattr(board, "raw", raw)
    monkeypatch.setattr(board, "forget", forget)

    async def run():
        on = peerway.on_message(SimpleNamespace(bot=None, bot_data={}), three(), asyncio.Event())
        message = {"op": "forget", "args": {"name": "studio", "at": 1.0}}
        assert await on(message) is False and taken == []   # whether it has taken a removed one's name is not known yet
        assert await on(message) is True and taken == [three().named("studio").id]     # names that stand in have no marks

    asyncio.run(run())


def test_taking_the_old_peer_off_by_hand_at_a_third_pc_leaves_the_new_one(quick):
    async def test(world, tg):
        girni, old, lab = await joined(world)
        await take_off(world, "page", girni, old, lab)
        await girni.minute(2)
        anew = Machine(world, "mercy", "22222222")
        await anew.minute()
        await lab.minute(2)
        assert lab.peers == {"girni", "mercy"}              # lab found the mark late and keeps the old one (27.8)
        lab.peers.discard("mercy")                          # vpc-root of lab takes it off and tells the agent the name
        lab.box.forgot("mercy")
        await minutes(lab, anew)
        stays(tg, anew)
        world.clock.at += MONTH
        lab = Machine(world, "lab", "cccccccc", lab.peers)  # its bot and agent start again: both read their files
        await minutes(lab, anew)
        stays(tg, anew)

    quick(test)
