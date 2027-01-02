"""The runner's own rules: the time a case has, what it says when something is late, the rows of two PCs, and a row
that waits for the owner's yes. No machine."""
import asyncio

import pytest

from vpc.tests.machines import oldpc, run
from vpc.tests.machines.case import Held
from vpc.tests.machines.cases import disasters_away
from vpc.tests.machines.test_table import Bench, case, column_run


def test_a_case_with_a_limit_of_its_own_is_not_cut_off_by_the_usual_one(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "TIMEOUT", 0.01)

    async def a_while(world):
        await asyncio.sleep(0.05)
        return "done"
    done = column_run(tmp_path, {"apps.open": case(a_while, limit=5), "net.warp": case(a_while)}, Bench())
    assert done["apps.open"]["result"] == "works"
    assert done["net.warp"]["why"] == "it did not end within 0 s"


def test_the_case_that_keeps_the_server_away_for_an_hour_has_time_for_more_than_the_hour(monkeypatch):
    waits = []

    async def away(world, minutes):
        waits.append(minutes * 60)
    monkeypatch.setattr(disasters_away, "away", away)
    long = disasters_away.CASES["disaster.server_away_long"]
    asyncio.run(long.do(None))
    assert (long.limit or run.SOAK_TIMEOUT) >= waits[0] + run.TIMEOUT      # and the rest of it what any case may take


def test_a_time_out_inside_a_case_is_not_told_as_the_limit_of_the_run(tmp_path):
    async def late(world):
        raise asyncio.TimeoutError("no answer from the door")
    done = column_run(tmp_path, {"apps.open": case(late)}, Bench(), rows=["apps.open"])
    why = done["apps.open"]["why"]
    assert done["apps.open"]["result"] == "fails" and "no answer from the door" in why and "600 s" not in why


def test_the_rows_of_two_pcs_can_be_named_after_joined(tmp_path, monkeypatch):
    seen = {}

    async def ran(options, column, *_):
        seen.update(column=column, rows=options.rows)
        return 0
    monkeypatch.setattr(run, "run", ran)
    monkeypatch.setattr(run, "stamp_of", lambda folder: {"release": "r"})
    monkeypatch.setattr(run.every_case, "load", dict)
    assert run.main(["--joined", "bot.move", "bot.once"], out=tmp_path) == 0
    assert seen == {"column": "joined", "rows": ["bot.move", "bot.once"]}
    with pytest.raises(SystemExit):
        run.main(["no-such-column"], out=tmp_path)


def test_a_row_that_waits_for_the_owner_s_yes_has_no_result_and_keeps_none_of_before(tmp_path):
    async def held(world):
        raise Held("it needs the owner's yes")
    run.keep(tmp_path, "22.04-x11", "apps.open", {"result": "works", "release": "r0"})
    done = column_run(tmp_path, {"apps.open": case(held), "net.warp": case()}, Bench())
    assert "apps.open" not in done and done["net.warp"]["result"] == "works"
    assert not (tmp_path / "22.04-x11/apps.open/error.txt").exists()


def test_nothing_unpacks_the_old_bot_until_the_owner_has_said_yes(monkeypatch):
    monkeypatch.delenv("VPC_OLD_BOT", raising=False)
    monkeypatch.setattr(oldpc.subprocess, "run", lambda *_, **__: pytest.fail("git was asked for the old bot"))
    with pytest.raises(Held, match="owner"):
        oldpc.old_bot({})
