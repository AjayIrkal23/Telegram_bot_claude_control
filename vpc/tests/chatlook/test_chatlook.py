"""The chat, every page drawn and every button pressed. The first test is the run itself: it writes vpc/web/qa/out/chat/ and fails
while a place of the list is reached by no walk, a line of a page function has never run, a press sends what the specification does not
name, a button is dead or cut off, Telegram refuses a page, or a popup is too long."""
import asyncio
import json
import time

import press
from agent import mark
from draw import page_html, read, shoot
from drawn import Lines
from places import button_sites, listed, notices, popups, sentences

def test_every_button_of_every_page_is_pressed_and_drawn(monkeypatch):
    seen = asyncio.run(press.walk_all(monkeypatch))
    findings = press.run_outputs(seen)
    print(json.dumps({**findings, "pages": len(seen.pages), "presses": len(seen.presses)}, indent=1))
    press.sheets()
    for kind in ("missing", "undrawn", "refused", "errors", "expect", "dead"):
        assert not findings[kind], (kind, findings[kind])
    assert not findings["cut"], findings["cut"]


def test_a_line_that_no_page_has_shown_is_undrawn(tmp_path, monkeypatch):
    """The page functions run marked, also for a module that has imported them before."""
    (tmp_path / "some_views.py").write_text(
        'def page(on):\n    """Says it."""\n    if on:\n        text = "● On"\n    else:\n        text = "○ Off"\n    return text\n\n\ndef other():\n    return 1\n')
    monkeypatch.syspath_prepend(tmp_path)
    from some_views import page
    lines = Lines()
    lines.watch(monkeypatch, [tmp_path / "some_views.py"])
    assert page(True) == "● On"
    assert lines.missing() == ['some_views.py#page: text = "○ Off"', "some_views.py#other: return 1"]


def test_the_list_holds_what_comes_without_a_tap():
    """The messages of vpc-root also where they stand in a class that Notices is made from, the bot's own sentences and its popups."""
    assert {"signed_in", "guessing", "watched", "asked"} <= {name.split(":")[-1] for name in notices()}
    assert sentences() and all(name.isupper() and " " in text for name, text in sentences().items())
    assert {"That button is from before.", "That question is old. Here it is again.", "That device is not paired any more."} <= set(popups())
    places = [item["place"] for item in listed({}, [])]
    assert len(places) == len(set(places)) and any(place.startswith("said:") for place in places) and any(place.startswith("popup:") for place in places)


def test_a_time_is_drawn_as_his_app_writes_it():
    now = time.time()
    text = '<b>girni</b> <tg-time unix="{}" format="{}">at 09:12</tg-time>'
    assert read(text.format(int(now - 7200), "r")) == "girni 2 hours ago" and read(text.format(int(now + 900), "r")) == "girni in 15 minutes"
    assert "ago" not in read(text.format(int(now - 7200), "dt"))


def test_a_button_that_no_walk_reaches_is_missing(tmp_path):
    code = tmp_path / "views.py"
    code.write_text('def page():\n    return [button("Restart", "r"), V.web("Open", url),\n            data.copy(), Btn(\n  "x", callback_data="k")]\n')
    places = [site["place"] for site in button_sites(code)]
    assert places == ["views.py#page/button[0]", "views.py#page/web[0]", "views.py#page/Btn[0]"]
    other = tmp_path / "peers.py"
    other.write_text('from views import button\ndef watch(back):\n    back()\n    link(1)\n    return button("x", "y")\n')
    assert [site["place"] for site in button_sites(other)] == ["peers.py#watch/button[0]"]
    seen = press.Seen()
    seen.made = {places[0]}
    found = [{"place": place} for place in places]
    assert press.missing(found, seen, {}) == places[1:]
    assert press.missing(found, seen, {places[1]: "only on a phone"}) == places[2:]


def test_a_button_that_a_phone_cuts_is_a_finding(tmp_path):
    long = "A folder with a name that no phone can show on one button at all"
    page = {"popup": "", "messages": [{"text": "<b>girni</b> › Projects", "rows": [[{"text": long}, {"text": long}], [{"text": "‹ girni"}]]}]}
    real, copy = shoot([page_html(page)] * 2, tmp_path, ["one", "two"], {1: 0})
    assert any(line.startswith("360 light") and long in line for line in real["cut"]), real
    assert not any('"‹ girni"' in line for line in real["cut"])
    assert (tmp_path / "one.png").stat().st_size > 1000
    # the planted copy is a picture of its own, with the fault named for whoever reads the verdicts
    assert not real["planted"] and copy["planted"] == "cut" and copy["cut"] == real["cut"]
    assert (tmp_path / "one.png").read_bytes() != (tmp_path / "two.png").read_bytes()


def test_a_planted_fault_can_be_seen(tmp_path):
    """A looker is held to it: a copy that looks like the real picture would fail everyone who is honest."""
    said = "<b>mercy</b>\nSigned out. This password lets nobody in any more."         # wide, so that half of a button is enough for its label
    page = {"popup": "", "messages": [{"text": said, "rows": [[{"text": "Set a new one"}], [{"text": "OK"}]]}]}
    _, copy = shoot([page_html(page)] * 2, tmp_path, ["one", "two"], {1: 0})
    assert copy["planted"] and (tmp_path / "one.png").read_bytes() != (tmp_path / "two.png").read_bytes()


def test_pages_that_a_looker_sees_as_one_are_drawn_once():
    def page(text, *labels):
        return {"popup": "", "messages": [{"text": text, "rows": [[{"data": "fm:mercy:x", "style": "", "text": label}] for label in labels]}]}

    one = press.shape(page("mercy › api · 3 files", "✓ n1.txt", "n2.txt", "n3.txt"))
    assert press.shape(page("girni › web · 12 files", "✓ n4.txt", "✓ n5.txt", "n6.txt")) == one      # names, figures, which rows are ticked
    assert press.shape(page("mercy › api · 3 files", "n1.txt", "n2.txt")) != one                    # nothing ticked looks different
    long = "a project with a very long folder name that goes on and on"
    assert press.shape(page(f"mercy › {long} · 3 files", "✓ n1.txt", "n2.txt")) != one              # a long name may be what breaks


def test_a_page_that_stands_only_while_something_is_asked_is_drawn_too():
    seen = press.Seen()
    asking, done = ({"id": 0, "text": text, "rows": []} for text in ("mercy › Status\n◐ Asking mercy…", "mercy › Status\n● On"))
    seen.pages["p"] = {"scenario": "s", "popup": "", "messages": [done]}
    seen.drawn = {"a": asking, "b": {**asking, "text": asking["text"].replace("mercy", "girni")}, "c": done}
    assert len(press.passed(seen)) == 1 and "◐" in press.passed(seen)[0]["text"]


def test_what_a_press_sends_is_held_against_the_expect_file():
    def pressed(pc: str, name: str, ident: str = "stop") -> list:
        sent = [{"pc": pc, "id": ident, "args": {"names": [name]}}, {"pc": pc, "id": "info", "args": {}}]      # what only looks is not named
        return [{"place": "p", "scene": "s", "data": f"y:mercy:{mark('rc-api')}:once", "sent": sent}]

    expect = {"route:y": [{"pc": "@1", "id": "stop", "args": {"names": ["@2"]}}]}
    assert press.expected(pressed("mercy", "rc-api"), expect) == []
    for wrong in (pressed("girni", "rc-api"), pressed("mercy", "rc-web"), pressed("mercy", "rc-api", "stop_older")):
        assert "does not name" in press.expected(wrong, expect)[0]
    assert "does not name" in press.expected(pressed("mercy", "rc-api"), {})[0]                     # an action nobody has written down
    assert "never sends" in press.expected([], expect)[0]
