"""The pages by themselves: what stands beside each other, in which order and in which colour (DESIGN.md). What the flows do with them is in
the tests of the flows; what each page looks like is drawn by vpc/tests/chatlook."""
import time

import pytest

import files_views
import login_views
import project_views
import session_views
import views
import vpc_views
from fakeassist import RESULT, STATUS
from fakechat import FRESH, INFO, SESSION
from github import GIT_NOT_SET
from pcs import Offline

LONG = "workshop-computer-02"       # as long as a PC may be called (contracts 3)
FOLDER = "CONVEYOR-SIGMA-AND-PUMPING-FINAL"


def labels(rows) -> list[list[str]]:
    return [[button.text for button in row] for row in rows]


def styles(rows) -> dict[str, str | None]:
    return {button.text: button.to_dict().get("style") for row in rows for button in row}


def pages_that_end_with_refresh(pc: str, label: str) -> dict:
    view = {"until": time.time() + 900, "id": "f1", "label": "Pictures", "up": None, "page": 0, "pages": 1, "rows": [], "marked": {"n": 0, "bytes": 0}}
    return {"guard": views.guard(pc, "● Watching"), "sessions": session_views.listing(pc, []), "status": vpc_views.status(pc, STATUS),
            "folder": files_views.folder(pc, view, False), "closed": files_views.closed(pc, None),
            "output": session_views.output(label, {**SESSION, "label": label, "tail": "ready"})}


def test_the_way_back_and_refresh_share_a_row_only_when_both_can_be_read():
    for name, (_, rows) in pages_that_end_with_refresh("girni", "girni").items():
        assert labels(rows)[-1] == ["‹ girni", "↻ Refresh"], name
    for name, (_, rows) in pages_that_end_with_refresh(LONG, LONG).items():
        assert labels(rows)[-2:] == [[f"‹ {LONG}"], ["↻ Refresh"]], name


def test_a_pc_with_a_long_name_has_a_row_of_its_own_on_the_first_page_and_in_the_status_of_all():
    names = ("mercy", "girni", LONG, "lab")
    _, rows = views.home([(name, INFO) for name in names])
    assert labels(rows) == [["mercy", "girni"], [LONG], ["lab"], ["↻ Refresh"]]
    _, rows = vpc_views.overview([(name, STATUS) for name in names])
    assert labels(rows) == [["mercy", "girni"], [LONG], ["lab"], ["‹ PCs", "↻ Refresh"]]


def test_what_is_wrong_with_a_pc_does_not_stand_like_another_pc():
    text, _ = views.home([("mercy", INFO), ("girni", FRESH), ("lab", "not reached from here")])
    edge = [line for line in text.splitlines() if line.startswith(("●", "○"))]
    assert len(edge) == 3 and all("<b>" in line for line in edge)
    assert "\n\u2003○ Not logged in to Claude or GitHub\n" in text
    for text, _ in (views.home([("girni", FRESH)]), vpc_views.overview([("mercy", STATUS), ("girni", FRESH)])):      # the card of one PC, and the status of all
        assert text.endswith("\n\u2003○ Not logged in to Claude or GitHub")


def test_a_page_that_failed_does_not_lead_back_to_itself():
    assert labels(views.broke("girni", "x", "m:girni")[1]) == [["↻ Try again"], ["‹ PCs"]]
    assert labels(views.broke("girni", "x", "ss:girni:0")[1]) == [["↻ Try again"], ["‹ girni"]]


def test_the_age_of_a_chat_is_never_what_gets_cut():
    old = [{"id": str(days), "title": "a title that is far too long for one button", "mtime": time.time() - days * 86400 - 60} for days in (0, 9, 99, 400)]
    _, rows = project_views.chats("girni", "api", "k", old)
    shown = [row[0].text for row in rows[:4]]
    assert [text[text.index("("):] for text in shown] == ["(1m)", "(9d)", "(99d)", "(400d)"]
    assert all(len(text) == views.LABEL or "… (" in text for text in shown) and all(len(text) <= views.LABEL for text in shown)


@pytest.mark.parametrize("tail, quoted", [("error: ended", False), ("error: ended\nPane is dead (status 1)\n", False), ("", False),
                                          ("claude remote-control\nerror: ended", True)])
def test_a_failed_start_does_not_say_the_same_line_twice(tail, quoted):
    text, _ = session_views.failed("girni", "api", session_views.reason(tail), tail, "n:girni:k")
    assert ("<blockquote" in text) is quoted and text.count("error: ended") == (2 if quoted else bool(tail))


def test_a_github_login_that_git_does_not_use_says_so_once():
    text, _ = login_views.github_done("girni", "failed", None, f"✓ Authentication complete.\n{GIT_NOT_SET}")
    assert text.count(GIT_NOT_SET) == 1 and "Authentication complete" in text
    assert "<blockquote" not in login_views.github_done("girni", "failed", None, GIT_NOT_SET)[0]


def test_two_devices_with_one_name_are_told_apart_to_the_last_letter():
    """The whole button is 34 characters, and its end is what tells them apart."""
    def device(ident: str, ago: float, door: str = "web") -> dict:
        return {"id": ident * 16, "label": "Chrome on Windows", "door": door, "browser": None if door == "tg" else "Chrome on Windows", "last_used": time.time() - ago}

    text, rows = vpc_views.devices("girni", {"browser_door": True, "rows": [device("a", 5), device("b", 400 * 86400), device("c", 7200, "tg")]}, None)
    shown = [row[0].text for row in rows[:3]]
    assert [label.split(" · ")[1] for label in shown] == ["browser now", "browser 400d", "Telegram 2h"]
    assert all(label.startswith("Remove Chrome") and len(label) <= views.LABEL for label in shown)
    assert "Chrome on Windows · Chrome on Windows" not in text and "Chrome on Windows · browser · " in text


def test_what_a_speed_test_did_not_count_is_not_called_nothing():
    assert "Used" not in vpc_views.speed_result("girni", {"down_mbps": 72.0, "up_mbps": None})[0]
    assert "Used 160 MB." in vpc_views.speed_result("girni", RESULT)[0]


def test_one_file_is_not_called_files():
    question = {"id": "q", "files": [{"name": "photo.jpg", "size": 600}]}
    assert files_views.question("girni", question, [], [], lambda view: None, False)[0].endswith("No PC answers now. It stays here.")
    question["files"] *= 2
    assert files_views.question("girni", question, [], [], lambda view: None, False)[0].endswith("No PC answers now. They stay here.")


def test_figures_stand_in_the_same_order_as_on_the_page_of_the_pc():
    status, page = vpc_views.status("girni", STATUS)[0], views.pc_page("girni", INFO, False)[0]
    assert status.index("RAM ") < status.index("CPU ") < status.index("Disk ") and page.index("RAM ") < page.index("CPU ")


def test_trying_again_is_the_one_blue_button_of_a_page_that_failed():
    pages = [views.trouble("girni", RuntimeError("x"), "m:girni"), views.trouble("girni", Offline("girni"), "m:girni"), views.broke(None, "x", "h"),
             views.guard_down("girni", "x"), vpc_views.failed("girni", "x", "vs:girni"), vpc_views.locked("girni", ["girni"], [], ["lab"], [], ["x"], "once"),
             session_views.failed("girni", "api", "x", "", "n:girni:k")]
    for _, rows in pages:
        assert [text for text, style in styles(rows).items() if style == "primary"] == ["↻ Try again"]
    assert styles(vpc_views.locked("girni", ["girni"], [], ["lab"], [], [], "once")[1])["Lock lab"] == "primary"    # nothing failed: that is the next step


def test_more_pcs_of_his_own_than_an_answer_names_still_leave_a_word_of_the_others():
    missed = [f"pc{n}" for n in range(50)]
    text, rows = vpc_views.locked("girni", ["girni"], ["lab", "office"], missed, [], [], "once")
    assert f"Not confirmed: lab and 1 more. Not reached from here: {', '.join(missed[:40])} and 10 more." in text and len(rows) == 41


def test_every_pc_is_named_in_the_status_of_all():
    text, _ = vpc_views.overview([("mercy", STATUS), ("girni", None), ("lab", False), ("office", "It did not answer in time.")])
    assert all(f"<b>{name}</b>" in text for name in ("mercy", "girni", "lab", "office"))
    assert vpc_views.overview([("lab", "lab did not answer in time.")])[0].endswith("✕ <b>lab</b>: did not answer in time.")      # once is enough


def test_a_page_with_nothing_on_it_says_so_with_the_sign_for_none():
    view = {"until": time.time() + 900, "id": "f1", "label": "Pictures", "up": None, "page": 0, "pages": 1, "rows": [], "marked": {"n": 0, "bytes": 0}}
    for text, _ in (project_views.chats("girni", FOLDER, "k", []), project_views.projects("girni", {"root": "/r", "names": []}), project_views.no_code("girni"),
                    project_views.projects("girni", {"root": "/r", "names": ["api"]}, query="zzz"), session_views.listing("girni", [])):
        assert text.splitlines()[1].startswith("○ ")
    assert files_views.folder("girni", view, False)[0].splitlines()[-1] == "○ Nothing to show in here."


def test_the_same_trouble_is_said_with_the_same_words():
    """pcs_ui.py says it for a PC that does not listen, views.py for one that a request did not reach."""
    from pcs_ui import AWAY
    assert views.offline("girni", "m:girni")[0].endswith(AWAY.split(". ")[1])
