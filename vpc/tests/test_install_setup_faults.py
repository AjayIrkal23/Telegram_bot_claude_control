"""What went wrong in the program itself: PCs that were not seen, packages that went without a question, an update that
cut off what ran, and a run of before that was taken for the one that was asked."""
import json
import os
import socket

from test_install_bench import PIN, world  # noqa: F401 - `world` is a fixture
from test_install_setup import installed
from test_install_text import ran
from test_install_text_faults import joined
from test_install_world import TOKEN, fake, old_bot, write  # noqa: F401 - `fake` is a fixture

from vpc.install import probes, remote, session, telegram, unattended
from vpc.install.questions import SHARED_BOT


def test_the_other_pcs_of_this_one_are_seen(world):
    installed(world)
    joined(world, page="theirs")
    setup = world.setup()
    rows = {row["what"]: row["text"] for row in setup.open()["installed"]["menu"]}
    assert "change:join" not in rows and "Your other PCs still have the old token: mercy." in rows["change:bot"]
    assert "sign-in for your others ends" in rows["change:shared"]
    setup.choose("change:name")
    assert setup.check("name", "mercy")["text"] == (        # no invitation: nothing to make anew
        "Another of your PCs is called mercy. If it is the same PC after a new setup, take the old one off the list first; "
        "otherwise give this PC another name.")
    setup.choose("remove")
    assert setup.plan({})["notes"][0].startswith("mercy lists your other PCs.")


def packaged(world) -> None:
    installed(world)
    write(world.root, "var/lib/vpc-setup/state.json",
          json.dumps({"state": "done", "packages": ["ffmpeg", "poppler-utils"]}))


def test_a_removal_takes_only_the_packages_that_he_left_ticked(world):
    packaged(world)
    setup = world.setup()
    setup.choose("remove")
    assert setup.plan({})["packages"] == ["ffmpeg", "poppler-utils"]
    assert setup.run_answers()["packages"] == []                    # without a question they stay (28.6)
    setup.plan({"packages": ["ffmpeg"]})
    assert setup.run_answers()["packages"] == ["ffmpeg"]


def test_the_line_after_a_removal_names_a_start_that_failed(world):
    installed(world)
    write(world.root, "var/lib/vpc-setup/before/claude-rc-bot.service", "[Service]\n")
    setup = world.setup()
    setup.choose("remove")
    setup.plan({})
    setup.run()
    world.part.rows = [{"n": 1, "state": "failed", "say": "Starting your old bot", "line": "no"}]
    world.part.ended = "ok"
    done = setup.progress(0, 0)["done"]
    assert "Your old bot did not start: no." in done and "runs again" not in done


def test_the_bot_that_stays_on_a_shared_pc_comes_with_the_warning(world):
    old_bot(world.root)
    setup = world.setup()
    setup.check("shared", {"who": "same"})
    told = setup.check("bot", {"keep": True})
    assert told["ok"] and told["level"] == "note" and SHARED_BOT in told["text"]
    assert TOKEN not in json.dumps(told)


def test_the_socket_of_somebody_elses_run_is_no_crash(world, monkeypatch, tmp_path):
    theirs = tmp_path / "theirs.sock"
    with socket.socket(socket.AF_UNIX) as listening:
        listening.bind(str(theirs))
        listening.listen(1)
        os.chmod(theirs, 0)                                          # as a socket of another group is to him
        monkeypatch.setattr(remote, "SOCK", str(theirs))
        assert world.setup().remote is None


def test_the_tenth_build_of_a_day_is_newer_than_the_second(world, tmp_path):
    app = session.App(world.setup(), tmp_path, "2026-12-25.2", seat=":0")
    assert "url" in app.second("2026-12-25.1", ":0") and not app.done.is_set()
    assert app.second("2026-12-25.10", ":0") == {"quit": True}


def answers(world) -> dict:
    return {"name": "studio", "shared": {"who": "no"}, "server": world.line(), "bot": {"token": TOKEN},
            "owner": 7, "folders": [], "pin": PIN}


def test_a_file_of_answers_does_not_repeat_the_run_that_is_still_served(world, monkeypatch):
    monkeypatch.setattr(telegram, "foreign", lambda token: False)
    ran(world)
    setup = world.setup()
    setup.remote, setup.kind = world.part, "remove"                  # a removal that ended some minutes ago
    assert unattended.run(setup, "", answers(world)) == 0
    assert [one.kind for one in world.launched] == ["new"]


def test_a_broken_run_is_put_back_by_the_program_alone(world, monkeypatch):
    """`sudo vpc setup --back --answers FILE` after a power cut: one run of the root part, and no second one planned."""
    monkeypatch.setattr(telegram, "foreign", lambda token: False)
    write(world.root, "var/lib/vpc-setup/state.json", json.dumps(
        {"state": "broken", "kind": "new", "step": 4, "of": 12, "say": "Files", "user": "", "direction": "on"}))
    ran(world)
    assert unattended.run(world.setup(), "back", {}) == 0
    assert [one.kind for one in world.launched] == ["resume"]


def test_a_run_from_a_file_that_fails_names_the_webhook_that_is_gone(world, monkeypatch, capsys):
    monkeypatch.setattr(telegram, "foreign", lambda token: False)
    world.telegram.hook = "https://hooks.example.com/x"
    ran(world, "failed")
    told = answers(world) | {"bot": {"token": TOKEN, "take": True}}
    assert unattended.run(world.setup(), "", told) == 1
    assert "The webhook at hooks.example.com was removed; nothing else was changed." in capsys.readouterr().out


def test_the_update_that_apt_starts_waits_for_what_runs(world, monkeypatch):
    installed(world)
    ran(world)
    running, naps = [["2 downloads"], ["2 downloads"]], []
    monkeypatch.setattr(probes.Probes, "running", lambda self: running.pop() if running else [])
    assert unattended.run(world.setup(), "update", {}, sleep=naps.append) == 0
    assert len(naps) == 2 and [one.kind for one in world.launched] == ["update"]


def test_the_update_waits_half_an_hour_and_then_goes_on(world, monkeypatch):
    installed(world)
    ran(world)
    monkeypatch.setattr(probes.Probes, "running", lambda self: ["the screen"])
    now = [0.0]

    def nap(seconds):
        now[0] += 600
    assert unattended.run(world.setup(), "update", {}, sleep=nap, clock=lambda: now[0]) == 0
    assert now[0] == 1800 and [one.kind for one in world.launched] == ["update"]
