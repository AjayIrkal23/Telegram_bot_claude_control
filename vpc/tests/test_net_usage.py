"""The record of the traffic (the history of the usage page), with a clock and a state folder of the test."""
import asyncio
import json
import time

import pytest
from vpc.agent.areas import network
from vpc.agent.network import record
from vpc.tests.data.net_dev.fakes import Clock, FakeCtx

START = time.mktime((2026, 12, 23, 10, 30, 0, 0, 0, -1))
HOUR = int(time.mktime((2026, 12, 23, 10, 0, 0, 0, 0, -1)))


def a_record(tmp_path, clock, counts, boot):
    return record.Record(str(tmp_path / "usage.json"), clock, read=lambda: counts, boot=lambda: boot[0])


def test_the_first_reading_only_sets_the_start_and_the_hours_add_up(tmp_path):
    clock, counts, boot = Clock(START), {"wlp": (1000, 100)}, ["b1"]
    kept = a_record(tmp_path, clock, counts, boot)
    kept.tick()
    assert kept.history("wlp", "hour") == {"since": int(START), "rows": []}
    for minute in (1, 2):
        clock.at = START + 60 * minute
        counts["wlp"] = (1000 + 500 * minute, 100 + 50 * minute)
        kept.tick()
    assert kept.history("wlp", "hour")["rows"] == [{"start": HOUR, "rx": 1000, "tx": 100}]
    clock.at = START + 3600
    counts["wlp"] = (3000, 300)
    kept.tick()
    rows = kept.history("wlp", "hour")["rows"]
    assert [(r["start"], r["rx"]) for r in rows] == [(HOUR, 1000), (HOUR + 3600, 1000)]
    assert kept.history("wlp", "day")["rows"][0]["rx"] == 2000 == kept.history("wlp", "month")["rows"][0]["rx"]


def test_a_restart_of_the_agent_goes_on_a_new_boot_and_a_counter_that_went_back_count_from_0(tmp_path):
    clock, counts, boot = Clock(START), {"wlp": (1000, 100)}, ["b1"]
    kept = a_record(tmp_path, clock, counts, boot)
    kept.tick()
    counts["wlp"] = (2000, 200)
    kept.tick()
    kept.save()
    anew = a_record(tmp_path, clock, counts, boot)                  # the agent starts again, same boot
    counts["wlp"] = (2500, 260)
    anew.tick()
    assert anew.history("wlp", "day")["rows"][0]["rx"] == 1500
    boot[0], counts["wlp"] = "b2", (4000, 400)     # the PC starts again: what is there is new, also when it is more
    anew.tick()
    assert anew.history("wlp", "day")["rows"][0]["rx"] == 5500
    counts["wlp"] = (100, 90)                                       # the port was taken down and up
    anew.tick()
    assert anew.history("wlp", "day")["rows"][0]["rx"] == 5600 and anew.history("wlp", "day")["rows"][0]["tx"] == 650
    assert anew.history("wlp", "day")["since"] == int(START)


def test_old_buckets_go(tmp_path):
    clock, counts, boot = Clock(START), {"wlp": (0, 0)}, ["b"]
    kept = a_record(tmp_path, clock, counts, boot)
    kept.tick()
    for hour in range(1, 61):
        clock.at = START + 3600 * hour
        counts["wlp"] = (hour, 0)
        kept.tick()
    assert len(kept.history("wlp", "hour")["rows"]) == 48 and len(kept.history("wlp", "day")["rows"]) == 3


def test_the_loop_records_once_a_minute_and_saves_every_five(tmp_path):
    clock, counts, boot = Clock(START), {"wlp": (0, 0)}, ["b"]
    kept = a_record(tmp_path, clock, counts, boot)
    waited = []

    async def sleep(seconds):
        waited.append(seconds)
        counts["wlp"] = (len(waited) * 10, 0)
        if len(waited) == 6:
            raise asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(record.keep_up(kept, sleep))
    assert waited == [60] * 6 and json.loads((tmp_path / "usage.json").read_text())["last"]["wlp"] == [50, 0]


def test_one_minute_that_fails_does_not_end_the_record(tmp_path):
    readings = []

    def read():
        readings.append(1)
        if len(readings) == 1:
            raise OSError("no space left")
        return {"wlp": (len(readings), 0)}
    kept = record.Record(str(tmp_path / "usage.json"), Clock(START), read=read, boot=lambda: "b")

    async def sleep(seconds):
        if len(readings) == 3:
            raise asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(record.keep_up(kept, sleep))
    assert kept.history("wlp", "hour")["rows"][0]["rx"] == 1


def test_net_history_answers_from_the_record_of_the_running_agent(tmp_path, monkeypatch):
    ctx = FakeCtx(state_dir=tmp_path)
    kept = a_record(tmp_path, Clock(START), {"wlp": (5, 5)}, ["b"])
    kept.tick()
    monkeypatch.setitem(network.RECORD, str(tmp_path), kept)
    assert asyncio.run(network.history(ctx, {"iface": "wlp", "period": "hour"})) == {"since": int(START), "rows": []}
