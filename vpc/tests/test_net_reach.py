"""`net.ping`, `net.public_ip` and `net.proxy.set`."""
import asyncio
import shutil

import pytest
from vpc.agent import env as programs
from vpc.agent.context import VpcError
from vpc.agent.network import proxy, reach, speed
from vpc.tests.data.net_dev.fakes import Desktop, FakeCtx, SpeedServer

PINGED = """PING 1.1.1.1 (1.1.1.1) 56(84) bytes of data.
64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=19.4 ms

--- 1.1.1.1 ping statistics ---
5 packets transmitted, 4 received, 20% packet loss, time 804ms
rtt min/avg/max/mdev = 18.100/19.400/21.000/0.900 ms
"""
DEAD = "--- x ping statistics ---\n5 packets transmitted, 0 received, +5 errors, 100% packet loss, time 4090ms\n"


def ping(host, *answer):
    ctx = FakeCtx(runs=[(["ping"], *answer)])
    return asyncio.run(reach.ping(ctx, {"host": host})), ctx                  # net.ping


def test_ping_gives_what_the_program_counted():
    answer, ctx = ping("1.1.1.1", PINGED)
    assert answer == {"host": "1.1.1.1", "sent": 5, "received": 4, "loss_pct": 20.0, "min_ms": 18.1, "avg_ms": 19.4,
                      "max_ms": 21.0}
    assert ctx.ran[0][-2:] == ["--", "1.1.1.1"]


def test_no_answer_is_an_answer_and_an_unknown_name_is_an_error():
    answer, _ = ping("x.invalid", 1, DEAD, "")
    assert answer["received"] == 0 and answer["avg_ms"] is None
    with pytest.raises(VpcError, match="not known"):
        ping("nope.invalid", 2, "", "ping: nope.invalid: Name or service not known\n")


@pytest.mark.parametrize("host", ["-f", "a b", "a;rm", "$(x)", "-c5", "host\nx", "", "a" * 260])
def test_a_host_that_is_no_name_runs_nothing(host):
    ctx = FakeCtx()
    with pytest.raises(VpcError):
        asyncio.run(reach.ping(ctx, {"host": host}))
    assert ctx.ran == []


@pytest.mark.parametrize("host", ["example.com", "192.168.29.1", "2405:201:d011::1", "fe80::1%eth0", "girni.local"])
def test_names_and_addresses_pass(host):
    ping(host, PINGED)


def test_public_address(monkeypatch):
    async def go():
        async with SpeedServer() as server:
            monkeypatch.setattr(speed, "BASE", server.base)
            return await reach.public_ip(FakeCtx(), {})                        # net.public_ip
    assert asyncio.run(go()) == {"ip": "203.0.113.7", "country": "IN", "colo": "MAA"}


def test_no_internet_is_said(monkeypatch):
    monkeypatch.setattr(speed, "BASE", "http://127.0.0.1:1")
    with pytest.raises(VpcError, match="does not say"):
        asyncio.run(reach.public_ip(FakeCtx(), {}))


ENV = {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/x", "XDG_RUNTIME_DIR": "/run/user/1000"}


def set_proxy(**args):
    ctx = Desktop(env=ENV)
    asyncio.run(proxy.set_(ctx, args))                                         # net.proxy.set
    return [argv[2:] for argv in ctx.ran]


def test_manual_proxy_writes_host_port_and_mode_last():
    calls = set_proxy(mode="manual", http="proxy.lan:3128", socks="")
    assert calls == [["org.gnome.system.proxy.http", "host", "'proxy.lan'"],
                     ["org.gnome.system.proxy.http", "port", "3128"],
                     ["org.gnome.system.proxy.socks", "host", "''"], ["org.gnome.system.proxy.socks", "port", "0"],
                     ["org.gnome.system.proxy", "mode", "'manual'"]]


def test_automatic_and_none():
    assert set_proxy(mode="auto", url="http://wpad/x.pac")[0] == ["org.gnome.system.proxy", "autoconfig-url",
                                                                  "'http://wpad/x.pac'"]
    assert set_proxy(mode="none") == [["org.gnome.system.proxy", "mode", "'none'"]]


@pytest.mark.parametrize("args", [
    {"mode": "manual", "http": "no-port"}, {"mode": "manual", "http": "h:0"}, {"mode": "manual", "https": "h:70000"},
    {"mode": "manual", "socks": "a'b:80"}, {"mode": "manual", "http": "ok:80", "https": "bad host:80"},
    {"mode": "auto", "url": "ftp://x"}, {"mode": "auto", "url": "http://x/' true"},
    {"mode": "manual", "http": "h:8²"}, {"mode": "auto", "url": "http://["}])
def test_a_bad_value_writes_nothing_at_all(args):
    ctx = FakeCtx(env=ENV, runs=[(["gsettings", "set"], "")])
    with pytest.raises(VpcError):
        asyncio.run(proxy.set_(ctx, args))
    assert ctx.ran == []


def test_a_pc_without_desktop_settings_has_no_proxy():
    ctx = FakeCtx(env=ENV, runs=[(["gsettings"], 1, "", "No such schema\n")])
    assert asyncio.run(proxy.read(ctx)) is None


def test_a_desktop_that_does_not_answer_leaves_the_proxy_out_and_the_rest_of_the_page_in():
    class Stuck(FakeCtx):
        async def env(self):
            raise VpcError("timeout", "busctl did not answer within 5 s.")
    assert asyncio.run(proxy.read(Stuck())) is None


def test_an_ipv6_proxy_is_shown_in_the_form_that_can_be_saved_again():
    held = ("org.gnome.system.proxy mode 'manual'\norg.gnome.system.proxy.http host 'fd00::1'\n"
            "org.gnome.system.proxy.http port 3128\n")
    shown = asyncio.run(proxy.read(FakeCtx(env=ENV, runs=[(["gsettings"], held)])))["http"]
    assert shown == "[fd00::1]:3128"
    assert set_proxy(mode="manual", http=shown)[0][-1] == "'fd00::1'"


def test_a_value_that_the_desktop_did_not_keep_is_said():
    """gsettings ends well and says nothing when the store of the desktop cannot be reached or written."""
    with pytest.raises(VpcError, match="did not keep"):
        asyncio.run(proxy.set_(Desktop(deaf=True, env=ENV), {"mode": "manual", "http": "a:1"}))
    asyncio.run(proxy.set_(Desktop(deaf=True, env=ENV), {"mode": "none"}))       # what holds already is no failure


class Real(FakeCtx):
    async def run(self, argv, stdin=None, timeout=20, env=None):
        return await programs.run(argv, stdin, timeout, env)


@pytest.mark.skipif(not shutil.which("gsettings"), reason="gsettings is not installed")
def test_the_real_gsettings_keeps_and_gives_back_every_value(tmp_path):
    """In a file of the test's own: this backend knows no bus, so it cannot reach the settings of the PC."""
    ctx = Real(env={"GSETTINGS_BACKEND": "keyfile", "XDG_CONFIG_HOME": str(tmp_path)})
    if asyncio.run(proxy.read(ctx)) is None:
        pytest.skip("the schemas of the desktop are not installed")
    asyncio.run(proxy.set_(ctx, {"mode": "manual", "http": "proxy.lan:3128", "https": "[fd00::1]:8443", "socks": ""}))
    held = {"mode": "manual", "http": "proxy.lan:3128", "https": "[fd00::1]:8443", "socks": "", "url": ""}
    assert asyncio.run(proxy.read(ctx)) == held
    asyncio.run(proxy.set_(ctx, {"mode": "auto", "url": "https://wpad.lan/x.pac?a=1&b=%20"}))
    assert asyncio.run(proxy.read(ctx)) == held | {"mode": "auto", "url": "https://wpad.lan/x.pac?a=1&b=%20"}


def test_two_saves_at_once_do_not_mix_their_values():
    ctx = Desktop(env=ENV)

    async def both():
        await asyncio.gather(proxy.set_(ctx, {"mode": "manual", "http": "a:1"}),
                             proxy.set_(ctx, {"mode": "manual", "http": "b:2"}))
    asyncio.run(both())
    assert [argv[-1] for argv in ctx.ran] == ["'a'", "1", "'manual'", "'b'", "2", "'manual'"]
