"""The record of the traffic (the history of the usage page), with a clock and a state folder of the test."""
import asyncio
import json
import threading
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


def test_a_port_that_comes_late_after_a_new_boot_counts_in_full(tmp_path):
    clock, counts, boot = Clock(START), {"wlp": (0, 0), "usb0": (5000, 500)}, ["b1"]
    kept = a_record(tmp_path, clock, counts, boot)
    kept.tick()
    boot[0] = "b2"
    del counts["usb0"]                                             # not there yet right after the start
    kept.tick()
    counts["usb0"] = (9000, 900)                                   # more than before the restart, and all of it new
    kept.tick()
    day = kept.history("usb0", "day")["rows"]
    assert [(r["rx"], r["tx"]) for r in day] == [(9000, 900)]


def test_a_clock_that_was_never_set_records_nothing_and_loses_nothing(tmp_path):
    clock, counts, boot = Clock(3600.0), {"wlp": (100, 10)}, ["b"]     # January 1970
    kept = a_record(tmp_path, clock, counts, boot)
    kept.tick()
    assert kept.history("wlp", "day") == {"since": None, "rows": []}
    clock.at = START
    kept.tick()
    counts["wlp"] = (700, 70)
    kept.tick()
    assert kept.history("wlp", "day")["since"] == int(START) and kept.history("wlp", "day")["rows"][0]["rx"] == 600


def test_a_clock_that_ran_ahead_shows_no_rows_of_the_future_and_deletes_none(tmp_path):
    ahead = START + 400 * 86400
    clock, counts, boot = Clock(ahead), {"wlp": (0, 0)}, ["b"]
    kept = a_record(tmp_path, clock, counts, boot)
    kept.tick()
    counts["wlp"] = (100, 1)
    kept.tick()
    clock.at, counts["wlp"] = START, (300, 3)                      # the clock is right again
    kept.tick()
    for period in ("hour", "day", "month"):
        shown = kept.history("wlp", period)
        assert shown["since"] == int(START) and [r["rx"] for r in shown["rows"]] == [200]
    clock.at = ahead
    assert [r["rx"] for r in kept.history("wlp", "day")["rows"]] == [200, 100]


def test_hours_are_kept_again_after_a_clock_that_ran_ahead_for_days(tmp_path):
    clock, counts, boot = Clock(START + 400 * 86400), {"wlp": (0, 0)}, ["b"]
    kept = a_record(tmp_path, clock, counts, boot)
    for hour in range(60):                                         # more hours of the future than are ever kept
        clock.at += 3600
        counts["wlp"] = (hour, 0)
        kept.tick()
    clock.at = START
    for _ in range(3):
        clock.at += 3600
        counts["wlp"] = (counts["wlp"][0] + 100, 0)
        kept.tick()
    assert [r["rx"] for r in kept.history("wlp", "hour")["rows"]] == [100, 100, 100]
    assert len(kept.data["ports"]["wlp"]["hour"]) == 48 + 3


@pytest.mark.parametrize("inside", [
    '{"last": null}', '{"ports": []}', '{"ports": {"wlp": {"hour": {"x": [1, 2]}}}}', '{"last": {"wlp": 5}}',
    '{"since": "x"}', '{"ports": {"wlp": {"day": {"1": [1]}}}}', '[1]', '{"since": 17'])
def test_a_damaged_record_is_put_aside_and_counting_goes_on(tmp_path, inside):
    (tmp_path / "usage.json").write_text(inside)
    counts = {"wlp": (5, 5)}
    kept = a_record(tmp_path, Clock(START), counts, ["b"])
    kept.tick()
    counts["wlp"] = (9, 6)
    kept.tick()
    assert [(r["rx"], r["tx"]) for r in kept.history("wlp", "day")["rows"]] == [(4, 1)]
    assert (tmp_path / "usage.json.damaged").read_text() == inside            # nothing is lost to whoever can read it


def test_saving_while_the_next_minute_is_counted_does_not_trip_over_it(tmp_path, monkeypatch):
    clock, counts, boot = Clock(START), {"wlp": (0, 0)}, ["b"]
    kept = a_record(tmp_path, clock, counts, boot)
    kept.tick()
    counts["wlp"] = (10, 1)
    kept.tick()
    others = []

    def walk(path, data):                                  # as json.dump goes through it, while another thread ticks
        for _ in data["ports"]["wlp"]["hour"]:
            clock.at += 3600
            others.append(threading.Thread(target=kept.tick))
            others[-1].start()
            others[-1].join(0.3)
    monkeypatch.setattr(record, "write_json", walk)
    kept.save()                                                    # the end of the agent, while the loop still counts
    others[0].join(5)
    assert len(kept.history("wlp", "hour")["rows"]) == 2


def test_net_history_answers_from_the_record_of_the_running_agent(tmp_path, monkeypatch):
    ctx = FakeCtx(state_dir=tmp_path)
    kept = a_record(tmp_path, Clock(START), {"wlp": (5, 5)}, ["b"])
    kept.tick()
    monkeypatch.setitem(network.RECORD, str(tmp_path), kept)
    assert asyncio.run(network.history(ctx, {"iface": "wlp", "period": "hour"})) == {"since": int(START), "rows": []}
