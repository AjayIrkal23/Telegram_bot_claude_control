"""The registry against the app that shows it: pages, places in the texts, arguments. And the levels written out once
more, because test_common_registry_doc.py is skipped on a PC without contracts.md."""
import re
from pathlib import Path

import pytest

from vpc.common import registry

AREAS = Path(registry.__file__).parents[1] / "web/src/areas"
# what a page fills in through `vars` (contracts 10.1); every other place in a text is an argument or the PC
FILLED = {"name", "why", "list", "stops", "note", "n", "title", "label", "mb", "warning", "when"}

LOCKED = """auth.lock auth.signout auth.pin.set vpc.lock_all vpc.chat.close push.get
net.public_ip net.ping net.history speed.run speed.history pkg.simulate""".split()
PIN_EACH_TIME = """auth.pin.change vpc.pair.code vpc.web.approve vpc.chat.files vpc.login.set vpc.login.control
vpc.login.trust term.root.new vpc.pc.invite vpc.pc.forget vpc.pc.alone vpc.bot.set
proc.protected svc.protected container.protected pkg.apt.upgrade pkg.apt.install pkg.apt.remove pkg.snap.install
pkg.snap.remove pkg.firmware.update power.unlock power.logout power.reboot power.off user.add user.delete user.admin
user.password sys.autologin sys.time sys.timezone sys.ssh sys.sharing guard.unlock
net.wifi.share net.mac.set net.vpn.import""".split()
ALSO_ON_A_SHARED_PC = """pm2.op pkg.snap.refresh sys.auto_updates
net.wifi.connect net.wifi.join net.wifi.forget net.wifi.radio net.wifi.off_for net.airplane_for net.device.set
net.ip.set net.dns.set net.ipv6.set net.autoconnect net.metered net.hotspot.start net.hotspot.stop net.vpn.up
net.vpn.down net.vpn.delete net.warp net.hosts.set net.firewall.enable net.firewall.rule""".split()


def test_what_a_locked_pc_does_and_what_needs_the_pin_each_time():
    def at(level: str, shared: bool) -> list[str]:
        return sorted(i for i in registry.load() if registry.level_for(i, shared) == level)
    assert at("L", False) == at("L", True) == sorted(LOCKED)
    assert at("D", False) == sorted(PIN_EACH_TIME)
    assert at("D", True) == sorted(PIN_EACH_TIME + ALSO_ON_A_SHARED_PC)


def test_root_runs_what_is_root_and_only_vpc_root_locks_and_lets_in():
    for action_id, entry in registry.load().items():
        if entry["level"] == "R" or action_id.startswith(("auth.", "rfiles.", "term.root.", "user.", "pkg.apt.")):
            assert entry["by"] == "R", action_id


# capability -> the beginnings of the actions that need it (contracts 5.1, 10.1)
NEEDS = {
    "desktop": ("windows.", "clip.", "screen.open", "display.apply", "apps.launch", "apps.open", "notify.send",
                "power.lock", "power.unlock", "power.screen_", "power.logout"),
    "wifi": ("net.wifi.", "net.airplane_for", "net.hotspot."), "bluetooth": ("bt.",), "docker": ("container.",),
    "claude": ("claude.", "github."), "face_guard": ("guard.",), "camera": ("cam.",), "sound_out": ("sound.test",),
    "pm2": ("pm2.",), "warp": ("net.warp",), "wake": ("power.wake",), "own": ("notify.forward",), "talk": ("talk.",),
    "printing": ("print.",), "gnome": ("sys.autologin", "notify.forward")}


def test_a_session_that_may_only_look_runs_what_contracts_25_4_names_and_no_other():
    assert registry.LOOK_ONLY == {"net.history", "speed.history", "push.get", "auth.lock", "auth.signout"}
    assert registry.LOOK_ONLY <= set(registry.load())


def test_what_an_action_needs_is_greyed_where_it_is_missing_and_nothing_else():
    for action_id, entry in registry.load().items():
        assert entry["needs"] == [cap for cap, begin in NEEDS.items() if action_id.startswith(begin)], action_id


def pages_that_name() -> dict[str, set[str]]:
    """action id -> the pages of the Settings tab whose own file names it."""
    found: dict[str, set[str]] = {}
    for index in AREAS.glob("*/index.tsx"):
        for page, component in re.findall(r"\b(?:page|device|system|desk)\('(\w+)'.*?\b(\w+Page)\b", index.read_text()):
            for action_id in re.findall(r"'(\w+(?:\.\w+)+)'", index.with_name(f"{component}.tsx").read_text()):
                found.setdefault(action_id, set()).add(page)
    return found


def test_the_search_opens_a_page_on_which_the_action_stands():
    named = {i: pages for i, pages in pages_that_name().items() if i in registry.load()}
    assert len(named) > 60
    assert {i: pages for i, pages in named.items() if registry.load()[i]["panel"] not in pages} == {}


def test_every_place_in_a_text_is_filled_by_somebody():
    """A misspelt one shows as nothing: "Stop  on girni?"."""
    for pc, shared in (("mercy", False), ("girni", True)):
        for entry in registry.for_pc(pc, shared):
            places = set(re.findall(r"\{(.*?)\}", entry["before"] + entry["after"]))
            always = {name for name, kind in entry["args"].items() if not kind.endswith("?")}
            assert places <= {"pc"} | always | FILLED, entry["id"]


def longest(kind: str) -> tuple[object, object]:
    """The largest value that `kind` takes, and one that it does not take."""
    base, _, inner = kind.rstrip("?").rstrip(")").partition("(")
    if base == "bool":
        return True, "on"
    if base == "path":
        return "/" + "a" * 4095, "/" + "a" * 4096
    if base == "enum":
        last = inner.split("|")[-1]
        return (int(last), last) if last.isdigit() else (last, f"{last} ")
    if base == "list":
        one = "/a" if inner.startswith("path") else "a"
        return [one] * int(inner.split(",")[1]), [one] * (int(inner.split(",")[1]) + 1)
    if base == "str":
        return "é" * int(inner), "é" * (int(inner) + 1)
    top = float(inner.split("..")[1]) if inner else 2.0**62
    return (int(top) if base == "int" else top), top * 4


@pytest.mark.parametrize("action_id", registry.load())
def test_every_argument_can_be_given_up_to_its_limit_and_not_beyond(action_id):
    kinds = registry.load()[action_id]["args"]
    full = {name: longest(kind)[0] for name, kind in kinds.items()}
    assert registry.validate(action_id, full) == full
    for name, kind in kinds.items():
        with pytest.raises(ValueError):
            registry.validate(action_id, full | {name: longest(kind)[1]})
        left_out = {key: value for key, value in full.items() if key != name}
        if kind.endswith("?"):
            assert registry.validate(action_id, left_out) == left_out
        else:
            with pytest.raises(ValueError):
                registry.validate(action_id, left_out)
