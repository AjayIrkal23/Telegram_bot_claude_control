"""The speed test against a server inside the test on 127.0.0.1, with short phases. Nothing reaches the internet."""
import asyncio
import json

import pytest
from vpc.agent.context import VpcError
from vpc.agent.network import counters, speed, speedtest
from vpc.agent.network.meter import Meter
from vpc.tests.data.net_dev.fakes import FakeCtx, SpeedServer

SHORT = speed.Plan(down_streams=2, down_bytes=200_000, down_seconds=0.5, down_warm=0.1, up_streams=2, up_bytes=100_000,
                   up_seconds=0.5, up_warm=0.1, probes=4, probe_every=0.1, quiet=0.2)


def measure(monkeypatch, plan=SHORT, used=lambda: None, **server_settings):
    async def go():
        async with SpeedServer() as server:
            monkeypatch.setattr(speed, "BASE", server.base)
            for key, value in server_settings.items():
                setattr(server, key, value)
            seen = []

            async def lost():
                return 0.0
            try:
                result = await speed.run(lambda *a: seen.append(a), lost, plan, used=used)
            finally:
                measure.server, measure.seen = server, seen
            return result
    return asyncio.run(go())


def test_a_run_gives_every_figure_of_the_contract(monkeypatch):
    result = measure(monkeypatch)
    assert set(result) == {"colo", "idle_ms", "jitter_ms", "loss_pct", "down_mbps", "up_mbps", "loaded_down_ms",
                           "loaded_up_ms", "bytes_down", "bytes_up", "other_down_mbps", "other_up_mbps"}
    assert result["other_down_mbps"] is None                    # no port counters to compare with
    assert result["colo"] == "MAA" and result["down_mbps"] > 0 and result["up_mbps"] > 0 and result["loss_pct"] == 0.0
    assert result["bytes_down"] > 200_000 and result["bytes_up"] > 100_000
    assert [phase for phase, *_ in measure.seen if phase in ("ping", "down", "up")][0] == "ping"
    assert {"down", "up"} <= {phase for phase, *_ in measure.seen}
    assert measure.server.agents == {"vpc-speedtest/1"}
    assert max(measure.server.asked) < 100_000_000
    assert all(got == declared for got, declared in measure.server.sent_to_us)


def test_the_set_up_of_a_connection_is_no_delay_of_the_line(monkeypatch):
    result = measure(monkeypatch, first_takes=0.3)
    assert result["idle_ms"] < 100 and result["jitter_ms"] < 50
    assert result["loaded_down_ms"] < 150 and result["loaded_up_ms"] < 150


def test_what_others_send_while_it_is_quiet_is_reported(monkeypatch):
    import time as clock
    # a port that carries 8 Mbit/s of somebody else's, whatever the test does
    result = measure(monkeypatch, used=lambda: (int(clock.monotonic() * 1e6), int(clock.monotonic() * 2e6)))
    assert 6 < result["other_down_mbps"] < 12 and 12 < result["other_up_mbps"] < 24


def test_a_cap_reached_inside_the_warm_up_is_no_speed_of_zero(monkeypatch):
    result = measure(monkeypatch, plan=speed.Plan(**(SHORT.__dict__ | {"cap": 300_000, "down_warm": 3.0, "up_warm": 3.0,
                                                                      "down_seconds": 5, "up_seconds": 5})))
    assert result["down_mbps"] > 0 and result["up_mbps"] > 0


def test_the_meter_takes_the_headers_off_and_keeps_what_is_left():
    now, port = [0.0], [1_000_000, 0]
    meter = Meter(1.0, 5.0, 10**9, lambda: now[0], lambda: tuple(port), 0)
    meter.add(500_000)                                      # warm-up: not counted, no mark yet
    now[0] = 1.0
    meter.add(0)
    now[0] = 3.0
    meter.add(1_000_000)
    port[0] += int(1_000_000 * 1.08) + 500_000              # ours with its headers, and half a megabyte of others
    assert meter.mbps() == pytest.approx(1_000_000 * 8 / 2 / 1e6)
    assert meter.others() == pytest.approx(500_000 * 8 / 2 / 1e6)
    port[0] -= 1_000_000                                    # less on the wire than handed over is never negative
    assert meter.others() == 0
    now[0] = 6.0
    meter.add(10)                                           # the window ends
    meter.add(9_000_000)                                    # what still comes is not of it
    assert meter.counted == 1_000_010


def test_the_real_plan_never_asks_for_100_mb():
    assert speed.PLAN.down_bytes <= speed.MOST_PER_REQUEST and speed.PLAN.up_bytes <= speed.MOST_PER_REQUEST
    assert speed.PLAN.cap == 1_500_000_000
    with pytest.raises(AssertionError):
        asyncio.run(speed.run(lambda *a: None, None, speed.Plan(down_bytes=100_000_000)))


def test_403_stops_and_says_so(monkeypatch):
    with pytest.raises(VpcError, match=r"refused the request \(403\)"):
        measure(monkeypatch, refuse=True)


def test_429_waits_and_goes_on(monkeypatch):
    result = measure(monkeypatch, busy=2)
    assert result["down_mbps"] > 0


def test_429_over_and_over_stops(monkeypatch):
    with pytest.raises(VpcError, match="limits how much may be tested"):
        measure(monkeypatch, busy=1000)


def test_a_long_limit_is_said_at_once_with_how_long_and_never_sat_out(monkeypatch):
    began = __import__("time").monotonic()
    with pytest.raises(VpcError, match="about 59 minutes"):                  # what Cloudflare asked for on 23 December
        measure(monkeypatch, busy=1000, retry_after="3512")
    assert __import__("time").monotonic() - began < 3


def test_a_lost_delay_probe_does_not_end_the_test_but_a_dead_server_does(monkeypatch):
    for lost in ((1,), (6,)):                               # the first warm-up, and one of the four counted probes
        result = measure(monkeypatch, lost=lost)
        assert result["down_mbps"] > 0 and result["idle_ms"] is not None
    with pytest.raises(VpcError, match="does not answer"):
        measure(monkeypatch, lost=tuple(range(1, 99)))


def test_no_direction_uses_more_than_its_cap(monkeypatch):
    result = measure(monkeypatch, plan=speed.Plan(**(SHORT.__dict__ | {"cap": 500_000, "down_seconds": 3,
                                                                      "up_seconds": 3})))
    assert result["bytes_down"] < 800_000 and result["bytes_up"] < 800_000


def test_delay_is_without_the_servers_own_time():
    real = 'cfSpeedEdge;dur=2, cfSpeedWorker;dur=20, cfL4;desc="?proto=TCP&rtt=19576&min_rtt=18514"'   # 23 December
    assert speed._server_ms({"server-timing": real}) == 22
    assert speed._server_ms({"server-timing": "cfL4;desc=x, cfRequestDuration;dur=12.5"}) == 12.5
    assert speed._server_ms({"server-timing": "other;dur=9"}) == 0 and speed._server_ms({}) == 0


def test_retry_after_is_seconds_or_a_date():
    class Answer:
        headers = {"retry-after": "7"}
    assert speed._wait(Answer()) == 7
    Answer.headers = {"retry-after": "Wed, 21 Oct 2015 07:28:00 GMT"}
    assert speed._wait(Answer()) == 0
    Answer.headers = {}
    assert speed._wait(Answer()) == 5


# the action, the topic and the history

def routes(tmp_path, monkeypatch):
    monkeypatch.setattr(counters, "wireless", lambda: ["wlp"])
    return [(["ip", "-j", "route", "show", "default"], '[{"dev":"wlp"}]'),
            (["iw", "dev"], "\tfreq: 2417.0\n\ttx bitrate: 130.0 MBit/s\n"),
            (["ping"], "20 packets transmitted, 20 received, 0% packet loss\n")]


def test_the_action_saves_the_result_and_the_topic_tells_it(tmp_path, monkeypatch):
    test = speedtest.SpeedTest()

    async def go():
        async with SpeedServer() as server:
            monkeypatch.setattr(speed, "BASE", server.base)
            monkeypatch.setattr(speed, "PLAN", SHORT)
            ctx = FakeCtx(runs=routes(tmp_path, monkeypatch), state_dir=tmp_path)
            told = []

            async def emit(state):
                told.append(state)
            watching = asyncio.ensure_future(test.watch(ctx, {}, emit))         # the topic speed
            running = asyncio.ensure_future(test.run(ctx, {}))                  # speed.run
            await asyncio.sleep(0.05)
            with pytest.raises(VpcError) as second:
                await test.run(ctx, {})
            assert second.value.code == "busy"
            result = await running
            await asyncio.sleep(0.05)
            watching.cancel()
            assert ctx.commands("ping")[0][:3] == ["ping", "-n", "-c"]
            return result, told, await test.history(ctx, {})                     # speed.history
    result, told, history = asyncio.run(go())
    assert result["iface"] == "wlp" and result["link"] == "Wi-Fi 2.4 GHz, 130 Mbit/s" and result["loss_pct"] == 0
    assert history == {"rows": [result]}
    assert told[0] == {"phase": "idle", "mbps": 0.0, "bytes": 0}
    assert told[-1]["phase"] == "done" and told[-1]["result"] == result
    assert {"ping", "down", "up"} <= {t["phase"] for t in told}
    assert json.loads((tmp_path / "speed.json").read_text()) == [result]


def test_it_goes_on_when_the_browser_is_gone(tmp_path, monkeypatch):
    test = speedtest.SpeedTest()

    async def go():
        async with SpeedServer() as server:
            monkeypatch.setattr(speed, "BASE", server.base)
            monkeypatch.setattr(speed, "PLAN", SHORT)
            ctx = FakeCtx(runs=routes(tmp_path, monkeypatch), state_dir=tmp_path)
            handler = asyncio.ensure_future(test.run(ctx, {}))
            await asyncio.sleep(0.1)
            handler.cancel()                                        # the connection was lost
            while test.running:
                await asyncio.sleep(0.05)
            return await test.history(ctx, {})
    assert len(asyncio.run(go())["rows"]) == 1


def test_not_while_the_screen_is_watched(tmp_path):
    ctx = FakeCtx(screens=1, state_dir=tmp_path)
    with pytest.raises(VpcError) as busy:
        asyncio.run(speedtest.SpeedTest().run(ctx, {}))
    assert busy.value.code == "busy" and ctx.ran == []


def test_a_failed_run_is_idle_again_and_keeps_nothing(tmp_path, monkeypatch):
    test = speedtest.SpeedTest()
    monkeypatch.setattr(speed, "BASE", "http://127.0.0.1:1")
    ctx = FakeCtx(runs=routes(tmp_path, monkeypatch), state_dir=tmp_path)
    with pytest.raises(VpcError, match="does not answer"):
        asyncio.run(test.run(ctx, {}))
    assert test.state["phase"] == "idle" and not test.running and not (tmp_path / "speed.json").exists()


def test_the_history_holds_the_last_30_newest_first(tmp_path):
    ctx = FakeCtx(state_dir=tmp_path)
    test = speedtest.SpeedTest()
    for i in range(33):
        test._keep(ctx, {"time": i})
    rows = asyncio.run(test.history(ctx, {}))["rows"]
    assert len(rows) == 30 and rows[0]["time"] == 32
