"""The gi helpers that answer with what this PC has: icons of apps, and what they say when something is wrong. Run for
real under /usr/bin/python3 with a home and a bus of their own."""
import base64
import json
import os
import select
import struct
import subprocess
import zlib

import pytest
from data.desktop.bus import Bus
from data.desktop.private import private_env

from vpc.agent.desktop import gs

XPM = '/* XPM */\nstatic char *x[] = {"2 2 1 1", "a c #ff0000", "aa", "aa"};\n'


def helper(program: str, ask: dict, env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(["/usr/bin/python3", "-I", "-B", str(gs.HELPERS / program)], input=json.dumps(ask), env=env,
                          capture_output=True, text=True, timeout=30)


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(side: int) -> bytes:
    """A picture of noise, which does not get small."""
    raw = b"".join(b"\0" + os.urandom(side * 3) for _ in range(side))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def test_an_icon_that_is_large_or_of_an_old_kind_comes_as_a_small_picture(tmp_path):
    env = private_env(tmp_path)
    apps = tmp_path / "data" / "applications"
    apps.mkdir(parents=True)
    # one answer holds a hundred of them and has to stay below 8 MB, so also one of 100 kB is made smaller
    pictures = {"big": ("big.png", png(400)), "middle": ("middle.png", png(180)), "old": ("old.xpm", XPM.encode()),
                "none": ("none.png", b"not one")}
    for name, (file, data) in pictures.items():
        (tmp_path / file).write_bytes(data)
        (apps / f"{name}.desktop").write_text(
            f"[Desktop Entry]\nType=Application\nName={name}\nExec=true\nIcon={tmp_path / file}\n")
    assert (tmp_path / "big.png").stat().st_size > 200_000
    done = helper("apps.py", {"op": "icons", "ids": [f"{name}.desktop" for name in pictures]}, env)
    assert done.returncode == 0, done.stderr[-500:]
    found = json.loads(done.stdout)
    assert sorted(found) == ["big.desktop", "middle.desktop", "old.desktop"]
    for picture in found.values():
        kind, data = picture.split(",", 1)
        assert kind == "data:image/png;base64" and len(base64.b64decode(data)) < 60_000


# A user namespace of its own; the PC's limit stays as it is. Without the group no change of dconf is heard in it.
NO_INOTIFY = ["unshare", "--user", "--map-root-user", "sh", "-c",
              "echo 0 > /proc/sys/user/max_inotify_instances && user=$1 group=$2 && shift 2 && "
              "exec unshare --user --map-user=$user --map-group=$group \"$@\"",
              "sh", str(os.getuid()), str(os.getgid())]


@pytest.mark.skipif(subprocess.run([*NO_INOTIFY, "true"], capture_output=True).returncode != 0,
                    reason="not here: user namespaces without root")
def test_the_watcher_works_also_when_no_file_can_be_watched(tmp_path):
    """One user has 128 inotify instances, and an editor and a few dev servers take them; the settings need none."""
    with Bus(tmp_path) as bus:
        bus.dconf()
        env = private_env(tmp_path) | bus.env
        watch = subprocess.Popen([*NO_INOTIFY, "/usr/bin/python3", "-I", "-B", str(gs.HELPERS / "watch.py")], env=env,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)

        def said() -> dict:
            assert select.select([watch.stdout], [], [], 10)[0], "the watcher says nothing"
            return json.loads(watch.stdout.readline() or '"the watcher has ended"')
        try:
            mouse = ["org.gnome.desktop.peripherals.mouse", "speed", None]
            watch.stdin.write(json.dumps({"seq": 1, "keys": [mouse]}).encode() + b"\n")
            assert said() == {"watching": 1}
            wrote = helper("gsettings.py", {"ops": [gs.op("write", tuple(mouse), value=0.5)]}, env)
            assert json.loads(wrote.stdout) == {"results": [{"ok": True}]}
            assert said() == {"changed": mouse}
        finally:
            watch.kill()
            watch.communicate()


def test_the_extension_helper_says_what_is_wrong_in_one_line(tmp_path):
    with Bus(tmp_path) as bus:                              # no extension on it
        done = helper("extension.py", {"method": "Windows", "arg": None}, bus.env)
    assert done.returncode == 1 and done.stdout == ""
    assert len(done.stderr.strip().splitlines()) == 1 and "in.docketrun.Pc1" in done.stderr
    assert "GError" not in done.stderr and "GDBus" not in done.stderr
