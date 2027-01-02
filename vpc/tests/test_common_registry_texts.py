"""What the questions must say (open points 5, 22, 26, 32)."""
import json

import pytest

from vpc.common import pcs, registry
from vpc.common.pcs import COPY as PCS


@pytest.fixture(autouse=True)
def the_list_of_the_tests(monkeypatch):
    """The two PCs of the tests, whatever the settings say of the PC that the tests run on."""
    monkeypatch.setattr(pcs, "_given", {"pcs": str(PCS)})

# the lock of everything is about every PC; power.wake and vpc.pc.alone are about the PC in {name}; an invitation is
# about a PC that is not there yet (the note that follows names this one)
ABOUT_ANOTHER = {"vpc.lock_all", "power.wake", "vpc.pc.alone", "vpc.pc.invite"}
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


@pytest.mark.parametrize("pc,shared", [("mercy", False), ("girni", True), ("third", False)])
def test_a_number_comes_with_its_word_and_a_restart_with_its_time(pc, shared):
    entries = of(pc, shared)
    assert entries["files.to_chat"]["before"].startswith("Send {n} from {pc} to your chat? Telegram keeps a copy.")
    assert entries["pkg.apt.upgrade"]["before"] == "Upgrade {n} on {pc}? {warning}"       # "1 package", never "1 packages"
    for action in ("power.reboot", "power.off"):
        assert "{when}?" in entries[action]["before"], action


def test_sheets_draw_plain_text():
    assert [i for i, e in registry.load().items() if "`" in str(e["before"]) + str(e["after"])] == []


def test_a_folder_that_takes_files_from_the_chat_says_what_one_of_them_can_be():
    assert of("mercy", False)["chat.folder"]["before"].endswith(
        "on {pc}? A file that arrives there can be one that programs read on their own, such as CLAUDE.md or conftest.py.")


def test_the_shortcuts_of_one_row_go_as_one_value():
    """40 entries with commands of 500 characters, which the agent allows, are one value of `settings.set`."""
    assert len(registry.validate("settings.set", {"id": "custom", "value": "x" * 40000})["value"]) == 40000
    with pytest.raises(ValueError):
        registry.validate("settings.set", {"id": "custom", "value": "x" * 40001})


def test_the_question_about_a_firewall_rule_is_short():
    """The rule itself, with whom it lets in, stands in a row below it: the page's tests look for that row."""
    for pc, shared in (("mercy", False), ("girni", True)):
        assert of(pc, shared)["net.firewall.rule"]["before"] == "{op} this rule on {pc}? It goes back in 60 s unless you keep it."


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
