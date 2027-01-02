"""Every root action has exactly one verb in the six modules of this package, and no verb is for anything else."""

import importlib
import inspect

import pytest

from vpc.common import registry
from vpc.common.actions import core, pcs, push
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401

AREAS = {
    name: importlib.import_module(f"vpc.root.areas.{name}")
    for name in ("system", "network", "files", "terminal", "devices", "desktop", "login")
}
# built elsewhere: the core's own, notifications, his other PCs (areas/pcs.py, contracts 27.6), files in the chat
ELSEWHERE = {entry["id"] for module in (core, pcs, push) for entry in module.ACTIONS} | {
    "vpc.chat.files",
    "vpc.chat.close",
}

OURS = """
proc.signal_any proc.protected proc.nice_any svc.system svc.protected container.op container.protected
pkg.apt.refresh pkg.apt.upgrade pkg.apt.install pkg.apt.remove pkg.snap.refresh pkg.snap.install pkg.snap.remove
pkg.firmware.update power.reboot power.off power.cancel user.add user.delete user.admin user.password
sys.autologin sys.ntp sys.time sys.timezone sys.hostname sys.ssh sys.auto_updates sys.report_problems
sys.connectivity_check
net.ports net.device.set net.wifi.scan net.wifi.connect net.wifi.join net.wifi.forget net.wifi.share net.wifi.radio
net.wifi.off_for net.airplane_for net.hotspot.start net.hotspot.stop net.ip.set net.dns.set net.ipv6.set net.mac.set
net.autoconnect net.metered net.vpn.up net.vpn.down net.vpn.import net.vpn.delete net.warp net.hosts.set
net.firewall.status net.firewall.enable net.firewall.rule
rfiles.list rfiles.stat rfiles.read rfiles.write rfiles.mkdir rfiles.rename rfiles.copy rfiles.move rfiles.delete
rfiles.chmod rfiles.chown rfiles.search rfiles.du rfiles.upload rfiles.download
term.root.new term.root.attach term.root.history term.root.paste term.root.rename term.root.close
drive.unlock apps.snap_connect
vpc.login.get vpc.login.set vpc.login.off vpc.login.control vpc.login.trust vpc.login.show vpc.login.allow
""".split()


def test_one_verb_for_every_root_action():
    wanted = {i for i, entry in registry.load().items() if entry["by"] == "R"} - ELSEWHERE
    there = [action for area in AREAS.values() for action in area.VERBS]
    assert sorted(there) == sorted(wanted) == sorted(OURS)


def test_verbs_streams_and_reads_are_what_the_core_calls():
    for area in AREAS.values():
        for verb in area.VERBS.values():
            assert inspect.iscoroutinefunction(verb) and len(inspect.signature(verb).parameters) == 3
        for stream in getattr(area, "STREAMS", {}).values():
            assert inspect.iscoroutinefunction(stream) and len(inspect.signature(stream).parameters) == 4
    assert set(AREAS["system"].READS) | set(AREAS["terminal"].READS) == {"smart", "bmc", "terms"}


def test_jobs_are_what_the_registry_says():
    """A row that promises a job is one whose verb starts one, and the other way round."""
    jobs = {i for i in OURS if registry.load()[i]["job"]}
    assert jobs == {
        i for i in OURS if i.startswith("pkg.") or i in ("rfiles.copy", "rfiles.move", "rfiles.search", "rfiles.du")
    }


@pytest.mark.parametrize("action", [i for i in OURS if registry.level_for(i, True) == "D"])
@scenario
async def test_danger_asks_for_the_pin_before_any_verb(lab, action):
    """On a shared PC, where most is danger. Whatever the arguments: without a proof nothing of it runs."""
    values = {"bool": True, "int": 1, "str": "x", "list": ["x"], "path": "/x"}
    args = {}
    for name, kind in registry.load()[action]["args"].items():
        base, _, inner = kind.rstrip("?").rstrip(")").partition("(")
        value = values.get(base) if base != "enum" else inner.split("|")[0]
        args[name] = int(value) if base == "enum" and value.isdigit() else value
        if base == "int" and inner:
            args[name] = int(inner.split("..")[0])
    async with lab(shared=True) as it:
        phone = await it.ready()
        await refused(phone.act(action, args, seal=phone.seal()), "need_pin")
        assert [argv for argv in it.argvs() if argv[0] != "busctl"] == []
