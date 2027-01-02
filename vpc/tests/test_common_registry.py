"""What the registry promises its users: texts and levels per PC, and arguments that are checked."""
import os

import pytest

from vpc.common import registry
from vpc.common.protocol import b64u


def of(pc: str, shared: bool) -> dict:
    return {e["id"]: e for e in registry.for_pc(pc, shared)}


def test_level_for_follows_the_shared_pc():
    assert registry.level_for("net.dns.set", False) == "R"
    assert registry.level_for("net.dns.set", True) == "D"
    assert registry.level_for("net.ports", True) == "R"          # only looks
    assert registry.level_for("pm2.op", True) == "D" and registry.level_for("pm2.op", False) == "U"
    with pytest.raises(ValueError):
        registry.level_for("no.such", False)


def test_what_is_danger_on_a_shared_pc_is_held_and_always_asks():
    girni, mercy = of("girni", True), of("mercy", False)
    assert mercy["net.wifi.radio"]["ask_if"] == {"on": False} and mercy["net.wifi.radio"]["ask"] == "tap"
    radio = girni["net.wifi.radio"]
    assert (radio["level"], radio["ask"], radio["ask_if"]) == ("D", "hold", {})
    assert radio["before"] == "Turn {on} Wi-Fi on {pc}?" and radio["after"] == "Wi-Fi is {on}."
    assert "level_shared" not in radio


def test_what_can_ask_has_a_text_on_both_pcs():
    for pc, shared in (("mercy", False), ("girni", True), ("third", True)):
        for entry in registry.for_pc(pc, shared):
            assert isinstance(entry["before"], str) and isinstance(entry["after"], str)
            if entry["ask"] or entry["level"] == "D":
                ends = ("?", ".", "{note}", "{why}", "{warning}")
                assert entry["before"].strip().endswith(ends), entry["id"]


def test_no_question_says_on_twice():
    """The page writes "on" or "off" for a switch: before "on {pc}" that reads "Turn the firewall on on mercy?"."""
    for entry in registry.for_pc("mercy", False):
        switches = [name for name, kind in entry["args"].items() if str(kind).startswith("bool")]
        assert not [name for name in switches if f"{{{name}}} on {{pc}}" in entry["before"]], entry["id"]


def test_texts_of_the_one_pc():
    girni, mercy, other = of("girni", True), of("mercy", False), of("third", False)
    # What each op does is said by the page (web/src/areas/system/Pm2Tab.tsx): a stop, a start and a restart cost different things.
    assert girni["pm2.op"]["before"] == mercy["pm2.op"]["before"] == "{op} {name} on {pc}?{note}"
    assert girni["power.reboot"]["before"].startswith("Restart {pc} {when}? {stops} What runs in terminal windows does not")
    asked = "Log out of {pc}? Apps close and the PC waits at the login screen"
    assert mercy["power.logout"]["before"].startswith(asked)
    assert girni["power.logout"]["before"] == mercy["power.logout"]["before"] + (
        " What others run in terminal windows stops and does not start again by itself.")
    assert girni["files.trash"]["before"] == "Move {n} to the trash of {pc}? It may be emptied there without notice."
    assert mercy["files.trash"]["before"] == "Move {n} to the trash of {pc}?"
    assert other["power.reboot"]["before"] == "Restart {pc} {when}?"


def test_a_restart_says_when_it_waits_for_a_password_at_its_own_keyboard(monkeypatch, tmp_path):
    table_of_disks = tmp_path / "crypttab"
    monkeypatch.setattr(registry, "CRYPTTAB", str(table_of_disks))
    for lines, told in (("", False), ("# none\n", False), ("data UUID=1 /etc/keys/data luks\n", False),
                        ("root UUID=2 none luks\n", True), ("swap /dev/sda2 /dev/urandom swap\nroot UUID=3 -\n", True)):
        table_of_disks.write_text(lines)
        for shared in (False, True):
            before = of("attic", shared)["power.reboot"]["before"]
            assert "{disk}" not in before and ("disk password at its own keyboard" in before) is told, (lines, shared)


def test_no_word_of_a_disk_password_where_the_pc_starts_by_itself(monkeypatch, tmp_path):
    table_of_disks, dracut = tmp_path / "crypttab", tmp_path / "dracut"
    monkeypatch.setattr(registry, "CRYPTTAB", str(table_of_disks))
    monkeypatch.setattr(registry, "DRACUT", str(dracut))

    def told(options: str) -> bool:
        table_of_disks.write_text(f"data UUID=1 none {options}\n")
        return "disk password" in of("attic", False)["power.reboot"]["before"]

    # neither option says that nobody asks: the initramfs ignores noauto, and fstab may still mount such a disk
    assert told("luks,noauto") and told("luks,nofail") and told("luks,initramfs,nofail")
    assert told("luks,tpm2-device=auto")                                # initramfs-tools ignores the option and asks
    dracut.touch()
    assert not told("luks,tpm2-device=auto")                            # dracut lets the TPM open it
    assert told("luks,tpm2-device=auto,tpm2-pin=yes") and told("luks,fido2-device=auto")    # both want him there
    table_of_disks.write_text("root UUID=2 none luks\ndata UUID=1 none luks,tpm2-device=auto\n")   # one is enough
    assert "disk password" in of("attic", False)["power.reboot"]["before"]


def test_a_new_root_terminal_asks_each_time_and_names_the_pc(monkeypatch):
    for pc, shared in (("mercy", False), ("girni", True), ("third", True)):
        entry = of(pc, shared)["term.root.new"]
        assert (entry["level"], entry["ask"], entry["ask_if"]) == ("D", "hold", {})
        assert entry["before"] == "Open a new root terminal on {pc}? It can do anything there."
    monkeypatch.setattr(registry, "system_of", lambda pc: "windows")
    assert of("mercy", False)["term.root.new"]["before"].startswith("Open a new administrator terminal on {pc}?")
    for other in ("attach", "history", "paste", "rename", "close"):
        assert registry.level_for(f"term.root.{other}", False) == "R", other
    assert registry.level_for("term.new", True) == "U" and registry.level_for("vpc.audit", False) == "U"


def test_for_pc_hands_out_copies():
    registry.for_pc("mercy", False)[0]["level"] = "X"
    changed = registry.for_pc("girni", True)
    changed[0]["args"]["injected"] = "bool"
    assert all(e["level"] in "LURD" for e in registry.load().values())
    assert all("injected" not in e["args"] for e in registry.for_pc("mercy", False))


def test_a_duplicate_id_is_refused():
    entry = dict(registry.load()["auth.lock"])
    with pytest.raises(ValueError, match="auth.lock"):
        registry.merge([[entry], [dict(entry)]])


def test_args_are_checked_and_unknown_keys_refused():
    ok = registry.validate("net.wifi.radio", {"on": False})
    assert ok == {"on": False}
    for bad in ({}, {"on": 0}, {"on": "false"}, {"on": False, "extra": 1}, ["on"], {"on": None}):
        with pytest.raises(ValueError):
            registry.validate("net.wifi.radio", bad)
    with pytest.raises(ValueError):
        registry.validate("no.such", {})


def test_optional_args_may_be_left_out_or_null():
    assert registry.validate("vpc.audit", {"limit": 5}) == {"limit": 5}
    assert registry.validate("vpc.audit", {"limit": 5, "before": None}) == {"limit": 5}
    assert registry.validate("auth.lock", None) == {}


@pytest.mark.parametrize("action,args", [
    ("vpc.audit", {"limit": 0}), ("vpc.audit", {"limit": 201}), ("vpc.audit", {"limit": True}),
    ("sound.volume", {"kind": "sink", "ref": "a", "value": 1.6}),
    ("sound.volume", {"kind": "sink", "ref": "a", "value": float("nan")}),
    ("sound.volume", {"kind": "speaker", "ref": "a", "value": 1}),
    ("vpc.devices.rename", {"device": "a" * 17, "label": "x"}),
    ("vpc.devices.rename", {"device": "a", "label": "x\x00"}),
    ("vpc.devices.rename", {"device": "a", "label": "\udcff"}),
    ("apps.icons", {"ids": ["a"] * 101}), ("apps.icons", {"ids": "a"}), ("apps.icons", {"ids": [1]}),
    ("power.reboot", {"delay_min": 2}), ("power.reboot", {"delay_min": "5"}), ("power.reboot", {"delay_min": True}),
])
def test_wrong_values_are_refused(action, args):
    with pytest.raises(ValueError):
        registry.validate(action, args)


@pytest.mark.parametrize("action,args", [
    ("vpc.audit", {"limit": 5, "before": 10**400}), ("vpc.audit", {"limit": 10**400}),
    ("sound.volume", {"kind": "sink", "ref": "r", "value": 10**400}),
])
def test_a_number_too_large_for_anything_is_a_value_error(action, args):
    with pytest.raises(ValueError):
        registry.validate(action, args)


def test_numbers_and_number_choices():
    assert registry.validate("power.reboot", {"delay_min": 15}) == {"delay_min": 15}
    assert registry.validate("sound.volume", {"kind": "sink", "ref": "r", "value": 1})["value"] == 1


@pytest.mark.parametrize("path", ["", "rel/a", "~/a", "/a/../etc", "/..", "/a\x00b", "/" + "a" * 5000, "/\udcff"])
def test_paths_must_be_absolute_and_go_nowhere_else(path):
    with pytest.raises(ValueError):
        registry.validate("files.stat", {"path": path})


def test_a_name_that_is_no_utf8_comes_as_path_b():
    raw = b"/tmp/bad\xff\nname"
    clean = registry.validate("files.stat", {"path_b": b64u(raw)})
    assert os.fsencode(clean["path"]) == raw
    with pytest.raises(ValueError):
        registry.validate("files.stat", {"path": "/a", "path_b": b64u(b"/b")})   # one of the two
    with pytest.raises(ValueError):
        registry.validate("files.stat", {"path_b": b64u(b"/a/../etc")})
    with pytest.raises(ValueError):
        registry.validate("files.stat", {"path_b": b64u(b"relative")})
    with pytest.raises(ValueError):
        registry.validate("vpc.devices.rename", {"device": "a", "label_b": "YQ"})  # only paths have the _b form


def test_lists_of_paths_take_both_forms():
    clean = registry.validate("files.trash", {"items": ["/a"], "items_b": [b64u(b"/b\xff")]})
    assert [os.fsencode(i) for i in clean["items"]] == [b"/a", b"/b\xff"]
    only = registry.validate("files.trash", {"items_b": [b64u(b"/c")]})
    assert only == {"items": ["/c"]}
    with pytest.raises(ValueError):
        registry.validate("files.trash", {})
    with pytest.raises(ValueError):
        registry.validate("files.trash", {"items": ["/a"] * 400, "items_b": [b64u(b"/b")] * 101})
