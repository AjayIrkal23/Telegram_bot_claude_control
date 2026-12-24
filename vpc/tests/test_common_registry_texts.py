"""What the questions must say (open points 5, 22, 26, 32)."""
import json

import pytest

from vpc.common import registry
from vpc.common.protect import PCS

# the lock of everything is about every PC; power.wake is about the PC in {name}
ABOUT_ANOTHER = {"vpc.lock_all", "power.wake"}
FETCH = "Everybody who can log in to girni can fetch it too."


def of(pc: str, shared: bool) -> dict:
    return {e["id"]: e for e in registry.for_pc(pc, shared)}


@pytest.mark.parametrize("pc,shared", [("mercy", False), ("girni", True)])
def test_every_question_names_the_pc(pc, shared):
    unnamed = {}
    for entry in registry.for_pc(pc, shared):
        before = entry["before"]
        if "?" in before and entry["id"] not in ABOUT_ANOTHER:
            end = before.index("?")
            asked = before[before.rfind(". ", 0, end) + 1:end]        # as the app cuts the question out
            if "{pc}" not in asked and pc not in asked:
                unnamed[entry["id"]] = asked.strip()
    assert unnamed == {}
    assert all("?" in e["before"] for e in registry.for_pc(pc, shared) if e["before"])


def test_the_questions_before_a_file_goes_to_the_chat_say_who_else_can_fetch_it(monkeypatch):
    for pc, shared in (("mercy", False), ("girni", True)):
        for action in ("files.to_chat", "vpc.chat.files"):
            assert of(pc, shared)[action]["before"].endswith(FETCH), (pc, action)
    monkeypatch.setattr(registry, "shared_pcs", lambda: ["girni", "lab"])
    assert "Everybody who can log in to girni or lab can fetch it too." in of("mercy", False)["files.to_chat"]["before"]
    monkeypatch.setattr(registry, "shared_pcs", lambda: [])
    for action in ("files.to_chat", "vpc.chat.files"):
        assert "fetch" not in of("mercy", False)[action]["before"]
    assert "{" not in of("mercy", False)["vpc.chat.files"]["before"].replace("{pc}", "").replace("{minutes}", "")


def test_pcs_json_holds_nothing_that_nobody_reads():
    read = {"name", "host", "system", "shared", "letter", "shape", "place", "wake"}      # not the old line colours
    assert {key for entry in json.loads(PCS.read_text()) for key in entry} <= read


def test_files_write_is_gone_and_as_root_it_stays():
    assert "files.write" not in registry.load()
    given = {"path": "/etc/x", "text": "a", "sha256": "0" * 64}
    assert registry.validate("rfiles.write", given) == given
    assert registry.level_for("rfiles.write", False) == "R"
    with pytest.raises(ValueError):
        registry.validate("files.write", given)
