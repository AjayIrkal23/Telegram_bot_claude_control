"""The watchers on a bad day: a disk that is really full, vpc-root away for a moment, a clock that is set."""

import asyncio
import errno

from vpc.agent import config
from vpc.agent.context import VpcError
from vpc.tests.data.push.watched import WANTED, watched

GB = 1024**3


def disk(avail: float, used: float = 442, total: float = 466) -> dict:
    """As the topic `slow` gives it on ext4: `avail` lacks what the file system keeps back for root."""
    return {"mount": "/", "fs": "ext4", "total": int(total * GB), "used": int(used * GB), "avail": int(avail * GB)}


def term(command: str) -> dict:
    return {"id": "t1", "title": "web", "command": command, "dead": False, "viewers": 0}


@watched
async def test_what_root_keeps_back_is_not_free_space(w):
    w.disks = [disk(5)]  # 24 GB lie free on the disk, 5 of them for his programs
    await w.step(300, 2)
    assert w.told() == [("disk", "The disk / is nearly full: 5 GB of 466 free.", "overview", "disk:/", False)]
    w.disks = [disk(40, used=400)]
    await w.step(300)
    w.disks = [disk(5)]
    await w.step(300, 2)
    assert len(w.told()) == 2


def test_a_full_disk_is_told_although_nothing_can_be_noted(monkeypatch):
    real = config.write_json

    def full(path, data):
        if str(path).endswith("watch.json"):
            raise OSError(errno.ENOSPC, "No space left on device")
        real(path, data)

    monkeypatch.setattr(config, "write_json", full)

    @watched
    async def scenario(w):
        w.disks = [disk(5)]
        await w.step(300, 3)
        assert [kind for kind, *_ in w.told()] == ["disk"]

    scenario()


@watched
async def test_what_was_noted_survives_a_start_at_which_vpc_root_does_not_answer(w):
    job = w.job()
    await asyncio.sleep(0.4)
    await w.step(61)
    w.root.replay = [("job", {**job, "state": "done"})]  # it ended while the agent was away
    w.root.answers["read"] = VpcError("failed", "away")
    await w.restart()
    await asyncio.sleep(0.4)
    await w.step(10, 2)
    assert w.told() == []
    w.root.answers["read"] = {"wanted": WANTED}
    await w.step(31, 4)
    assert w.told() == [("job", "Upgrade 12 packages has ended.", "activity", "job:j1", False)]


@watched
async def test_a_command_that_ended_while_vpc_root_was_away_is_told_afterwards_and_once(w):
    w.terms = [term("npm")]
    await w.step(10)
    await w.step(61)
    w.root.answers["notice"] = VpcError("failed", "away")
    w.terms = [term("zsh")]
    await w.step(10, 2)
    refused = len(w.told())
    w.root.answers["notice"] = True
    await w.step(10, 2)
    taken = len(w.told())
    await w.step(10, 3)
    assert refused >= 1 and taken == refused + 1 == len(w.told())
    assert set(w.told()) == {("job", "npm in web has ended.", "terminal", "term:t1", False)}


@watched
async def test_a_full_disk_is_told_later_when_vpc_root_wants_to_hear_nothing_more_this_hour(w):
    w.root.answers["notice"] = VpcError("busy", "Twenty notifications an hour are enough.")
    w.disks = [disk(5)]
    await w.step(300)
    refused = len(w.told())
    w.root.answers["notice"] = True
    await w.step(300, 3)
    assert refused == 1 and [kind for kind, *_ in w.told()] == ["disk", "disk"]


@watched
async def test_two_disks_with_long_names_stay_two_messages(w):
    folder = "/media/docketrun/" + "a very long name of a backup disk " * 3
    w.disks = [{**disk(5), "mount": folder + end} for end in ("one", "two")]
    await w.step(300)
    tags = {tag for *_, tag, _ in w.told()}
    assert len(tags) == 2 and all(len(tag) <= 60 and tag.startswith("disk:/media/") for tag in tags)


@watched
async def test_a_root_terminal_that_vpc_root_does_not_list_for_a_moment_has_not_begun_anew(w):
    apt, own = {**term("apt"), "id": "r1", "root": True}, term("npm")
    w.terms = [apt, own]
    await w.step(10)
    await w.step(40)
    w.terms = []  # vpc-root is started again, and his own was closed
    await w.step(10)
    w.terms = [apt]
    await w.step(10)
    w.terms = [{**apt, "command": "bash"}, {**own, "command": "bash"}]
    await w.step(10, 2)
    assert [text for _, text, *_ in w.told()] == ["apt in web has ended."]


@watched
async def test_a_clock_that_is_set_forward_makes_no_long_command_out_of_a_short_one(w):
    w.terms = [term("npm")]
    await w.step(10)
    real = w.app.clock.now
    w.app.clock.now = lambda: real() + 3600  # the time server has just spoken
    w.terms = [term("zsh")]
    await w.step(10, 2)
    assert w.told() == []
