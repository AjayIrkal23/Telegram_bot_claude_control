"""What an installed PC makes of its list of PCs (contracts 20.1, 27.1): the page file, the manifest, the look."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from vpc.common import page

VPC = Path(__file__).resolve().parents[1]
ME = {"name": "desk", "host": "pc-desk.example", "system": "linux", "shared": False, "place": ""}
BOX = {"name": "box", "host": "pc-box.example", "system": "linux", "shared": True, "place": "rack"}


def test_look_is_the_letter_and_the_form():
    assert page.look("girni", True) == {"letter": "G", "shape": "square"}
    assert page.look("mercy", False) == {"letter": "M", "shape": "circle"}
    assert page.look("-9x", False)["letter"] == "9"


def test_page_file_names_this_pc_first():
    changes = [{"n": n} for n in range(14)]
    shown = page.page_json(ME, [{**BOX, "root_pub": "secret", "wake": "aa:bb"}], "b7", changes, "helper_bot", True, None)
    assert shown["pc"] == "desk" and shown["build"] == "b7" and shown["bot"] == "helper_bot"
    assert shown["caa"] is True and shown["home"] is None
    assert [one["name"] for one in shown["pcs"]] == ["desk", "box"]
    assert shown["pcs"][1] == {"name": "box", "host": "pc-box.example", "system": "linux", "shared": True,
                               "letter": "B", "shape": "square", "place": "rack"}
    assert shown["changes"] == changes[:10]


def test_manifest_of_the_listing_pc_and_of_another():
    first = page.manifest(ME, [BOX], [])
    assert first["name"] == "Docketrun Assist" and first["short_name"] == "Assist"
    assert [one["name"] for one in first["shortcuts"]] == ["Screen of desk", "Terminal of desk", "box", "desk"]
    assert first["screenshots"] == []
    other = page.manifest(BOX, [], ["wide-home"])
    assert other["name"] == "Docketrun Assist box" and other["short_name"] == "Assist box"
    assert [one["name"] for one in other["shortcuts"]] == ["Screen of box", "Terminal of box", "box"]
    assert [one["src"] for one in other["screenshots"]] == ["/icons/shots/wide-home.png"]
    assert page.manifest(ME, [], [])["name"] == "Docketrun Assist"
    assert page.manifest(ME, [], [], first=False)["name"] == "Docketrun Assist desk"
    assert page.manifest(BOX, [], [], first=True)["name"] == "Docketrun Assist"


def test_no_screen_without_a_desktop():
    names = [one["name"] for one in page.manifest({**ME, "desktop": False}, [], [])["shortcuts"]]
    assert names == ["Terminal of desk", "desk"]


def test_a_pc_without_a_picture_of_its_own_gets_the_common_one():
    icons = {one["name"]: one["icons"][0]["src"] for one in page.manifest(ME, [{**BOX, "name": "mercy"}], [])["shortcuts"]}
    assert icons["mercy"] == "/icons/mercy-192.png" and icons["desk"] == "/icons/icon-192.png"
    assert "screen-192" in icons["Screen of desk"]


@pytest.mark.skipif(not shutil.which("node"), reason="no node here")
def test_the_same_as_the_script_that_makes_them_for_the_tests():
    pcs = json.loads((VPC / "pcs.json").read_text())
    script = ("import { manifestFor, pcs } from './web/scripts/manifests.mjs';"
              "console.log(JSON.stringify(pcs.map((pc) => manifestFor(pc))))")
    run = subprocess.run(["node", "--experimental-strip-types", "--input-type=module", "-e", script], cwd=VPC,
                         capture_output=True, text=True, check=True, timeout=30)
    theirs = json.loads(run.stdout)
    shots = ["phone-home", "phone-terminal", "wide-home"]
    assert page.manifest(pcs[0], pcs[1:], shots) == theirs[0]
    assert page.manifest(pcs[1], [], shots, first=False) == theirs[1]
    for one, look in zip(pcs, (page.look(pc["name"], pc["shared"]) for pc in pcs)):
        assert {"letter": one["letter"], "shape": one["shape"]} == look


def test_the_pictures_that_there_are():
    folder, shots = page.pictures()
    assert (folder / "icon-192.png").is_file() and shots == ["phone-home", "phone-terminal", "wide-home"]
