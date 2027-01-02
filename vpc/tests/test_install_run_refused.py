"""The update after `apt` that is refused before its root part (contracts 28.1, 28.6): it waits for a run that is going,
and whatever else stops it stands in `last` and comes into the chat."""
import json
import time

import pytest
from test_install_bench import World
from test_install_setup import installed
from test_install_world import TOKEN, HOME, fake, write  # noqa: F401 - `fake` is a fixture

from vpc.install import main, state, unattended
from vpc.install.answering import Refused


def _world(tmp_path, monkeypatch, telegram, **programs) -> World:
    world = World(tmp_path, monkeypatch, **programs)
    world.telegram = telegram
    installed(world)
    write(world.root, f"{HOME}/.config/claude-rc-bot/bot.env", f"TELEGRAM_BOT_TOKEN={TOKEN}\nALLOWED_USER_IDS=7\n")
    telegram.tell("/start", 7)
    world.part.ended = "ok"
    return world


def _told(world) -> list[str]:
    return [args["text"] for _, method, args in world.telegram.asked if method == "sendmessage"]


def _last(world) -> dict:
    return json.loads((world.root / "etc/vpc/setup.json").read_text()).get("last")


def test_a_planned_restart_is_noted_and_told(tmp_path, monkeypatch, fake):  # noqa: F811
    due = json.dumps({"type": "(st)", "data": ["reboot", int((time.time() + 3600) * 1e6)]})
    world = _world(tmp_path, monkeypatch, fake, busctl=due)
    with pytest.raises(Refused, match="restart is planned"):
        unattended.run(world.setup(), "update", {})
    last = _last(world)
    assert (last["kind"], last["ok"]) == ("update", False) and "restart is planned" in last["say"]
    assert len(_told(world)) == 1 and _told(world)[0].startswith("The update of studio did not work: A restart")
    assert _told(world)[0].endswith("Version 2026-12-24.1 stays.") and world.launched == []


def test_a_setup_that_was_broken_off_is_told(tmp_path, monkeypatch, fake):  # noqa: F811
    world = _world(tmp_path, monkeypatch, fake)
    write(world.root, "var/lib/vpc-setup/state.json", json.dumps(
        {"kind": "repair", "state": "broken", "step": 3, "of": 9, "say": "x", "direction": "on", "user": "u"}))
    with pytest.raises(Refused, match="broken off"):
        unattended.run(world.setup(), "update", {})
    assert not _last(world)["ok"] and _told(world)[0].endswith("Open the setup on that PC to finish it.")


def test_a_pc_that_cannot_be_set_up_any_more_is_told(tmp_path, monkeypatch, fake):  # noqa: F811
    world = _world(tmp_path, monkeypatch, fake)
    write(world.root, "etc/os-release", 'ID=ubuntu\nVERSION_ID="25.10"\nPRETTY_NAME="Ubuntu 25.10"\n')
    assert unattended.run(world.setup(), "update", {}) == 2
    assert not _last(world)["ok"] and len(_told(world)) == 1


def _older(world, *argv) -> int:
    make = lambda release, staging: world.setup(staging=staging)  # noqa: E731
    return main.main(list(argv), env={}, make=make, program=world.release.root)


def test_an_update_with_an_older_version_is_noted_and_told(tmp_path, monkeypatch, fake):  # noqa: F811
    world = _world(tmp_path, monkeypatch, fake)
    installed(world, build="2030-01-01.1")
    assert _older(world, "--update", "--dry-run") == 2 and _told(world) == []       # a look changes nothing
    assert _older(world, "--repair") == 2 and _told(world) == []                    # he reads that one himself
    assert _older(world, "--update") == 2
    assert "older than the installed one" in _last(world)["say"] and not _last(world)["ok"]
    assert len(_told(world)) == 1 and _told(world)[0].endswith("Version 2030-01-01.1 stays.")


def test_a_refusal_from_outside_waits_for_a_run_that_is_going(tmp_path, monkeypatch, fake):  # noqa: F811
    world = _world(tmp_path, monkeypatch, fake)
    held, slept = state.lock(world.root), []
    held.__enter__()

    def sleep(seconds):
        assert _told(world) == []                   # nothing is written while the other run goes
        slept.append(seconds)
        held.__exit__(None, None, None)

    unattended.refused(world.setup(), "No.", sleep=sleep)
    assert slept == [10] and _last(world)["say"] == "No." and len(_told(world)) == 1


def test_it_waits_for_a_run_that_is_going_and_then_updates(tmp_path, monkeypatch, fake):  # noqa: F811
    world = _world(tmp_path, monkeypatch, fake)
    held, slept = state.lock(world.root), []
    held.__enter__()

    def sleep(seconds):
        slept.append(seconds)
        if len(slept) == 3:
            held.__exit__(None, None, None)

    assert unattended.run(world.setup(), "update", {}, sleep=sleep) == 0
    assert len(slept) >= 3 and [one.kind for one in world.launched] == ["update"]
    assert _told(world) == []
