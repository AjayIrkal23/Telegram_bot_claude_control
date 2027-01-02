"""Which encoder a PC takes, and what each one of this PC makes (contracts 14.2)."""
import json
import re
import subprocess
from types import SimpleNamespace

import pytest
from test_screen_world import ALL, DATA, H264, PYTHON, needs

from vpc.screen import recipes as module
from vpc.screen.recipes import awake, fit, recipes

SOFT = ["jpegenc", "openh264enc", "vp8enc", "x264enc"]
MERCY = SOFT + ["nvautogpuh264enc", "nvh264enc", "vah264enc"]
GIRNI = SOFT + ["nvh264enc", "nvh264device1enc", "nvh264device2enc", "nvjpegenc", "nvh265enc"]


def names(codecs, there, kbit=4000, idle=lambda: [], awake=True) -> list[str]:
    """Each encoder once, in the order in which it is tried."""
    found = [re.search(r"(\w+) name=enc", one.chain)[1] for one in recipes(codecs, there, kbit, idle, lambda: awake)]
    return list(dict.fromkeys(found))


def test_the_order():
    assert names(ALL, MERCY) == ["nvh264enc", "vah264enc", "x264enc", "openh264enc", "vp8enc", "jpegenc"]
    assert names(ALL, MERCY, awake=False)[:3] == ["vah264enc", "nvh264enc", "x264enc"]      # a laptop on its battery
    assert names(ALL, SOFT) == ["x264enc", "openh264enc", "vp8enc", "jpegenc"]                  # no graphics card
    assert names(ALL, ["vp8enc", "jpegenc"]) == ["vp8enc", "jpegenc"]                           # a bare Ubuntu
    assert names(ALL, SOFT + ["vah264lpenc"])[0] == "vah264lpenc"                               # a newer Intel chip
    assert names(ALL, SOFT + ["varenderD129h264enc"])[0] == "varenderD129h264enc"               # the second chip
    assert "varenderD129postproc" in recipes(ALL, ["varenderD129h264enc"], 4000)[0].chain


@pytest.mark.parametrize("states,on", [(["active"], True), (["suspended"], False), (["unsupported"], True), ([], False),
                                       (["suspended", "suspending"], False), (["suspended", "active"], True)])
def test_a_sleeping_card(tmp_path, states, on):
    """`unsupported` says a card that never sleeps."""
    for number, state in enumerate(states):
        folder = tmp_path / f"0000:0{number}:00.0"
        folder.mkdir()
        (folder / "status").write_text(state + "\n")
    assert awake(f"{tmp_path}/*/status") is on


def test_a_card_that_has_just_gone(tmp_path):
    """Its file is there but cannot be read; the other cards still count."""
    (tmp_path / "gone" / "status").mkdir(parents=True)
    (tmp_path / "here").mkdir()
    (tmp_path / "here" / "status").write_text("active\n")
    assert awake(f"{tmp_path}/*/status") is True


@pytest.mark.parametrize("says,order", [
    ("0, 96, 4601\n1, 0, 17\n2, 0, 20\n", [1, 2, 0]),
    ("0, [N/A], 4601\n1, [Unknown Error], 17\n2, 0, 20\n", [2]),     # a card that fell out does not hide the others
    ("No devices were found\n", []), ("", [])])
def test_how_busy_the_cards_are(monkeypatch, says, order):
    monkeypatch.setattr(module.subprocess, "run", lambda *_, **__: SimpleNamespace(stdout=says))
    assert module.idle_cards() == order


@pytest.mark.parametrize("error", [FileNotFoundError(), subprocess.TimeoutExpired("nvidia-smi", 3)])
def test_no_answer_about_the_cards(monkeypatch, error):
    def run(*_, **__):
        raise error
    monkeypatch.setattr(module.subprocess, "run", run)
    assert module.idle_cards() == []


def test_every_recipe_names_its_colours():
    """NVIDIA's encoder of GStreamer 1.20, given plain pictures of the desktop, makes a film in which dark grey 31 is
    shown as 15 and light 216 as 230."""
    assert all("colorimetry=" in one.chain for one in recipes(ALL, MERCY, 4000))


def test_the_card_that_has_time():
    assert names(ALL, GIRNI, idle=lambda: [2, 1, 0])[:3] == ["nvh264device2enc", "nvh264device1enc", "nvh264enc"]
    assert names(ALL, GIRNI, idle=lambda: [])[:3] == ["nvh264enc", "nvh264device1enc", "nvh264device2enc"]

    def not_asked():
        raise AssertionError("nvidia-smi takes a while; with one card nobody has to ask")
    assert names(ALL, MERCY, idle=not_asked)


def test_what_the_app_can_show_decides():
    assert names(["vp8"], MERCY) == ["vp8enc"] and names(["jpeg"], MERCY) == ["jpegenc"]
    assert names([], MERCY) == names(["av1", "hevc"], MERCY) == []
    assert "openh264enc" not in names(["avc1.640028"], SOFT)            # it makes only the plain profile
    for codecs, profile in ((["avc1.42C028"], "constrained-baseline"), (["avc1.640028"], "high")):
        chains = [one.chain for one in recipes(codecs, MERCY, 4000) if "openh264" not in one.chain]
        assert chains and all(f"profile={profile}" in chain for chain in chains)


def test_on_a_weak_line_the_processor_comes_first():
    """The graphics chip answers every new bit rate with a large key frame."""
    assert names(H264, MERCY, kbit=600) == ["x264enc", "openh264enc", "nvh264enc", "vah264enc"]
    assert names(H264, ["vah264enc"], kbit=600) == ["vah264enc"]


@pytest.mark.parametrize("size,maxw,out", [((1920, 1080), 1280, (1280, 720)), ((1920, 1080), 3840, (1920, 1080)),
                                           ((3840, 2160), 3840, (3840, 2160)), ((1366, 768), 1001, (1000, 562)),
                                           ((1080, 1920), 640, (640, 1138)), ((5120, 1440), 3840, (3840, 1080)),
                                           ((200, 50), 320, (200, 64)), ((2880, 5120), 3840, (2304, 4096))])
def test_sizes(size, maxw, out):
    assert fit(size, maxw) == out


@needs(PYTHON)
def test_every_encoder_of_this_pc():
    done = subprocess.run([PYTHON, "-I", str(DATA / "encoders.py")], capture_output=True, text=True, timeout=110)
    rows = [json.loads(line) for line in done.stdout.splitlines()]
    assert {"x264enc", "openh264enc", "vp8enc", "jpegenc"} <= {row["name"] for row in rows}, done.stderr[-2000:]
    for row in rows:
        name = f"{row['name']} {'cbr' if row['cbr'] else ''}"
        assert "failed" not in row, (name, row)
        assert row["codec"] == {"vp8enc": "vp8", "jpegenc": "jpeg"}.get(row["name"], row["codec"]), name
        assert row["size"] == [1280, 720] and row["keys"][0] == 0, name
        assert row["left"] == 0, f"{name} leaves {row['left']} files open"     # of 1024: each new size opens another one
        if row["turns"]:
            # 0 is the first picture, 10 was asked for; 6 follows the new bit rate, only where that cannot be helped,
            # and then the encoder has to know it, also the one that is opened after it
            assert row["keys"] == ([0, 10] if row["smooth"] else [0, 6, 10]), name
            assert row["next"] is row["smooth"], name
            assert row["smooth"] or row["name"].startswith(("nv", "va")), name
            assert max(row["bytes"][1:5]) < row["bytes"][0] or row["name"].startswith("nv"), name
        else:
            assert row["keys"] == list(range(15)), name
        dark, light = row["greys"]
        assert abs(dark - 31) <= 4 and abs(light - 216) <= 4, f"{name} makes other colours: {row['greys']}"
    assert "considering it as error" not in done.stderr     # openh264, asked for more bits than it was opened with
