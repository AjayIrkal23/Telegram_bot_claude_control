"""A speed test on a bad day: a slow line, a server that takes nothing, a stream that breaks, pings that are blocked,
a full disk and a damaged history. The server stands inside the test on 127.0.0.1."""
import asyncio
import dataclasses
import time

import pytest
from vpc.agent.context import VpcError
from vpc.agent.network import speed, speedtest
from vpc.tests.data.net_dev.fakes import FakeCtx, SpeedServer
from vpc.tests.test_net_speed import SHORT, measure, routes

# one body takes longer than the whole window, which is long enough for the sockets' buffers to be refilled
BIG = dataclasses.replace(SHORT, up_bytes=30_000_000, up_seconds=2.0)


def test_an_upload_slower_than_its_window_gives_a_figure_and_ends_with_the_window(monkeypatch):
    began = time.monotonic()
    result = measure(monkeypatch, plan=BIG, up_pause=0.02)     # about 3 MB/s: ten seconds for one body
    assert result["up_mbps"] > 0 and time.monotonic() - began < 6


def test_a_server_that_takes_no_upload_is_said_and_never_waited_for(monkeypatch):
    began = time.monotonic()
    with pytest.raises(VpcError, match="does not answer"):
        measure(monkeypatch, plan=dataclasses.replace(BIG, up_warm=0.3), up_dead=True)
    assert time.monotonic() - began < 6


def test_an_upload_refused_before_it_was_read_is_said_with_its_reason(monkeypatch):
    """The refusal is lost with the connection that the server cuts; that must not look like a dead server."""
    with pytest.raises(VpcError, match="limits how much may be tested.*about 59 minutes"):
        measure(monkeypatch, up_limited=True, retry_after="3512")


def test_a_slow_download_has_a_figure_and_not_zero(monkeypatch):
    result = measure(monkeypatch, piece=2000, down_pause=0.04)     # 50 kB/s a stream: under 64 KiB in the window
    assert result["down_mbps"] > 0


def test_one_download_that_breaks_is_started_again(monkeypatch):
    result = measure(monkeypatch, drop=(1,))
    assert result["down_mbps"] > 0 and measure.server.downloads > 2


def test_downloads_that_always_break_end_the_test(monkeypatch):
    with pytest.raises(VpcError, match="does not answer"):
        measure(monkeypatch, drop=range(1, 10_000))


def test_the_pings_are_back_before_the_line_is_filled(monkeypatch):
    """What gets lost in the crowd of the test's own data is no loss of the line."""
    seen, ended = [], []

    async def go():
        async with SpeedServer() as server:
            monkeypatch.setattr(speed, "BASE", server.base)

            async def lost():
                await asyncio.sleep(0.6)
                ended.append(len(seen))
                return 0.0
            await speed.run(lambda *a: seen.append(a), lost, SHORT)
    asyncio.run(go())
    assert {phase for phase, *_ in seen[:ended[0]]} == {"ping"}


def test_what_is_used_so_far_goes_on_from_the_download_to_the_upload(monkeypatch):
    result = measure(monkeypatch)
    sizes = [size for _, _, size in measure.seen]
    assert sizes == sorted(sizes) and sizes[-1] == result["bytes_down"] + result["bytes_up"]


def test_the_gauge_moves_in_the_seconds_that_the_result_leaves_out(monkeypatch):
    measure(monkeypatch, plan=dataclasses.replace(SHORT, down_warm=0.4, up_warm=0.4))
    for phase in ("down", "up"):
        early = [mbps for name, mbps, size in measure.seen if name == phase][1]           # 0.25 s after its beginning
        assert early > 0


def a_run(tmp_path, monkeypatch, runs=None):
    """`speed.run` as the app calls it."""
    test = speedtest.SpeedTest()
    ctx = FakeCtx(runs=runs or routes(tmp_path, monkeypatch), state_dir=tmp_path)

    async def go():
        async with SpeedServer() as server:
            monkeypatch.setattr(speed, "BASE", server.base)
            monkeypatch.setattr(speed, "PLAN", SHORT)
            return await test.run(ctx, {})
    return asyncio.run(go()), test, ctx


def test_pings_that_never_come_back_while_data_flows_are_not_called_loss(tmp_path, monkeypatch):
    runs = routes(tmp_path, monkeypatch)[:2]
    runs.append((["ping"], 1, "20 packets transmitted, 0 received, 100% packet loss, time 4000ms\n", ""))
    result, _, _ = a_run(tmp_path, monkeypatch, runs)
    assert result["loss_pct"] is None


def test_a_full_disk_costs_the_history_and_not_the_result(tmp_path, monkeypatch):
    def full(path, data):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(speedtest, "write_json", full)
    result, test, _ = a_run(tmp_path, monkeypatch)
    assert result["down_mbps"] > 0 and test.state["phase"] == "done" and test.state["result"] == result


def test_a_damaged_history_is_empty_and_the_next_result_is_kept(tmp_path):
    (tmp_path / "speed.json").write_text('{"rows": "not a list"}')
    ctx, test = FakeCtx(state_dir=tmp_path), speedtest.SpeedTest()
    assert asyncio.run(test.history(ctx, {})) == {"rows": []}
    test._keep(ctx, {"time": 1})
    assert asyncio.run(test.history(ctx, {})) == {"rows": [{"time": 1}]}
