"""The gi helper of the settings (ui-settings.md 3): the real program under /usr/bin/python3, with the schemas of this
PC, writing into a private keyfile. A bad value or an unknown key is refused and the rest of the batch still runs."""
import json
import subprocess
from pathlib import Path

import pytest
from data.desktop.private import keyfile, private_env, tripwire

HELPER = Path(__file__).resolve().parents[1] / "agent" / "helpers" / "gsettings.py"
DI, CUSTOM = "org.gnome.desktop.interface", "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"
PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/"


@pytest.fixture
def run(tmp_path):
    env = private_env(tmp_path)
    tripwire(env)

    def call(*ops):
        done = subprocess.run(["/usr/bin/python3", "-I", "-B", str(HELPER)], input=json.dumps({"ops": ops}), env=env,
                              capture_output=True, text=True, timeout=30)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)["results"]
    return call


def read(schema, key, **more):
    return {"op": "read", "schema": schema, "key": key, **more}


def write(schema, key, value, **more):
    return {"op": "write", "schema": schema, "key": key, "value": value, **more}


@pytest.mark.parametrize("schema,key,value,more", [
    (DI, "enable-animations", False, {}), (DI, "text-scaling-factor", 1.25, {}), (DI, "cursor-size", 48, {}),
    (DI, "color-scheme", "prefer-dark", {}), ("org.gnome.desktop.session", "idle-delay", 300, {}),
    ("org.gnome.desktop.wm.keybindings", "close", ["<Super>q", "<Alt>F4"], {}),
    ("org.gnome.desktop.input-sources", "sources", [["xkb", "us"], ["xkb", "in+kan"]], {}),
    (CUSTOM, "name", "Terminal here", {"path": PATH}),
    ("org.gnome.settings-daemon.plugins.color", "night-light-schedule-from", 20.5, {}),
])
def test_writes_and_reads_back_every_type(run, tmp_path, schema, key, value, more):
    written, back = run(write(schema, key, value, **more), read(schema, key, **more))
    assert written["ok"] and back["ok"] and back["value"] == value and back["user"] is True
    assert key in keyfile(tmp_path).read_text()


def test_says_type_range_and_choices(run):
    scheme, warmth = run(read(DI, "color-scheme"), read("org.gnome.settings-daemon.plugins.color",
                                                        "night-light-temperature"))
    assert scheme["type"] == "s" and "prefer-dark" in scheme["choices"] and scheme["user"] is False
    assert warmth["type"] == "u" and scheme["writable"] is True


@pytest.mark.parametrize("op,why", [
    (write(DI, "color-scheme", "purple"), "range"), (write(DI, "enable-animations", "yes"), "type"),
    (write(DI, "cursor-size", True), "type"), (write(DI, "cursor-size", 2**40), "type"),
    (write(DI, "text-scaling-factor", float("nan")), "type"), (write(DI, "text-scaling-factor", 9.0), "range"),
    (write(DI, "no-such-key", True), "key"), (write("org.example.nothing", "x", True), "schema"),
    (write(CUSTOM, "name", "x"), "path"), (write(DI, "enable-animations", True, path="/a/"), "path"),
    (write(CUSTOM, "name", "x", path="relative"), "path"), (write(DI, "enable-animations", [True]), "type"),
    (write("org.gnome.desktop.wm.keybindings", "close", ["a", 3]), "type"),
    (write("org.gnome.desktop.input-sources", "sources", [["xkb"]]), "type"),
])
def test_refuses_what_is_wrong_and_goes_on(run, op, why):
    refused, fine = run(op, read(DI, "cursor-size"))
    assert refused == {"ok": False, "why": why}
    assert fine["ok"]


def test_reset_goes_back_to_the_default(run):
    before, = run(read(DI, "cursor-size"))
    _, reset, after = run(write(DI, "cursor-size", 96), {"op": "reset", "schema": DI, "key": "cursor-size"},
                          read(DI, "cursor-size"))
    assert reset["ok"] and after["value"] == before["value"] and after["user"] is False


def test_lists_the_keys_of_a_schema_with_their_words(run):
    found, = run({"op": "keys", "schema": "org.gnome.desktop.wm.keybindings"})
    close = next(one for one in found["keys"] if one["key"] == "close")
    assert close["type"] == "as" and close["summary"]


def test_a_schema_that_is_not_there(run):
    assert run({"op": "keys", "schema": "org.example.nothing"}) == [{"ok": False, "why": "schema"}]


def test_bad_input_is_an_error_and_no_crash_of_the_batch(run):
    assert run({"op": "dance"}, {}) == [{"ok": False, "why": "op"}, {"ok": False, "why": "op"}]
