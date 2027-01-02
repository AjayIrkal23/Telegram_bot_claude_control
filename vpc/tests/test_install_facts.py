"""What facts() reads of a made-up PC, and when it says that a PC cannot be set up."""
import json
import os
import sqlite3
from contextlib import closing

import pytest
from test_install_world import HOME, ME, TOKEN, Programs, looked, made_pc, old_bot, write

from vpc.install import facts, facts_bot


def test_his_pc_with_the_old_bot(tmp_path):
    root = made_pc(tmp_path)
    folder = old_bot(root)
    found = looked(root)
    assert (found["ubuntu"], found["desktop"], found["gnome"], found["session"]) == ("22.04", "gnome", "42", "x11")
    assert found["bot"] == {"folder": folder, "unit": "claude-rc-bot.service", "env": f"{folder}/.env"}
    assert found["bot_says"] == {"name": "girni", "folders": [f"{HOME}/CODE_FILES", f"{HOME}/Documents"],
                                 "owners": [1, 55], "bot_id": 4242}
    assert found["user"] == ME.pw_name and found["sudo"] and found["wake"] == "aa:bb:cc:dd:ee:ff"
    assert found["claude"].endswith("/claude") and found["gh"] == "/usr/bin/gh"
    assert TOKEN not in json.dumps(found) and facts.refusal(found) is None


def test_the_folders_that_a_setup_would_have_to_make_are_noted(tmp_path):
    root, extensions = made_pc(tmp_path), ".local/share/gnome-shell/extensions"
    assert looked(root)["folders_missing"] == [".config/claude-rc-bot", ".config/systemd/user", ".config/systemd",
                                               extensions]
    (root / HOME.lstrip("/") / ".config/systemd/user").mkdir(parents=True)
    (root / HOME.lstrip("/") / extensions).mkdir(parents=True, exist_ok=True)
    assert looked(root)["folders_missing"] == [".config/claude-rc-bot"]


def test_a_server_without_a_desktop(tmp_path):
    root = made_pc(tmp_path, desktop=False)
    found = looked(root, Programs(**{"loginctl list-sessions": "", "shell": "claude=\ngh=\n",
                                     "systemctl is-active NetworkManager": None}))
    assert (found["desktop"], found["session"], found["claude"], found["gh"]) == ("none", "none", None, None)
    assert found["network_manager"] is False and facts.refusal(found) is None


@pytest.mark.parametrize("kind, ident, release, system", [
    ("newer", "ubuntu", "25.10", "Ubuntu 25.10"), ("debian", "debian", "13", "Debian GNU/Linux 13")])
def test_another_system_is_refused(tmp_path, kind, ident, release, system):
    found = looked(made_pc(tmp_path, release=release, system=system, ident=ident))
    assert f"This PC has {system}. Nothing was changed." in facts.refusal(found)


def test_no_sudo_no_room_and_another_owner(tmp_path):
    root = made_pc(tmp_path)
    plain = looked(root, Programs(**{f"id -nG {ME.pw_name}": "users"}))
    assert "administrator's password" in facts.refusal(plain)
    assert "2 GB have to be free on /. There are 100 MB." == facts.refusal(looked(root) | {"free_mb": 100})
    write(root, "etc/vpc/setup.json", json.dumps({"build": "2026-12-25.1", "form": "app", "user": "somebody"}))
    assert facts.refusal(looked(root)) == "Docketrun Assist on this PC belongs to somebody."


def test_others_that_can_sign_in_are_named(tmp_path):
    root = made_pc(tmp_path)
    with (root / "etc/passwd").open("a") as out:
        out.write("colleague:x:1500:1500::/home/colleague:/bin/bash\nnobody:x:65534:65534::/:/usr/sbin/nologin\n")
    found = looked(root, Programs(**{"loginctl list-sessions": f"2 {ME.pw_uid} {ME.pw_name} seat0\n9 1500 c"}))
    assert found["others"] == {"users": ["colleague"], "sessions": 1}


def test_a_pc_that_is_set_up_brings_its_answers(tmp_path):
    root = made_pc(tmp_path)
    write(root, "etc/vpc/setup.json", json.dumps({"build": "2026-12-25.1", "form": "app", "name": "studio",
                                                  "user": ME.pw_name, "shared": {"who": "own"}}))
    write(root, "etc/vpc/page.json", json.dumps({"bot": "fake_bot", "caa": True}))
    write(root, f"{HOME}/.config/vpc/agent.json", json.dumps({"host": "pc.example.org", "projects_roots": ["/a"]}))
    write(root, f"{HOME}/.config/claude-rc-bot/bot.env", f"TELEGRAM_BOT_TOKEN={TOKEN}\nALLOWED_USER_IDS=7\n", 0o600)
    book = root / HOME.lstrip("/") / ".local/state/claude-rc-bot/book.sqlite"
    book.parent.mkdir(parents=True)
    rows = [{"command": "pc_ffffffff", "description": json.dumps({"n": "mercy"})}]
    with closing(sqlite3.connect(book)) as db, db:
        db.execute("CREATE TABLE note(key TEXT PRIMARY KEY, value TEXT)")
        db.execute("INSERT INTO note VALUES('board', ?)", (json.dumps(rows),))
    found = looked(root)
    assert found["installed"]["host"] == "pc.example.org" and found["others_on_bot"] is True
    assert found["answers"] == {"name": "studio", "shared": {"who": "own"}, "folders": ["/a"], "owner": 7,
                                "bot_id": 4242, "bot_username": "fake_bot", "caa": True}
    assert TOKEN not in json.dumps(found)
    rows[0]["command"] = f"pc_{facts_bot.pc_id(root)}"          # its own entry is not another PC
    with closing(sqlite3.connect(book)) as db, db:
        db.execute("UPDATE note SET value=? WHERE key='board'", (json.dumps(rows),))
    assert looked(root)["others_on_bot"] is False


def test_a_broken_off_run_and_what_was_kept(tmp_path):
    root = made_pc(tmp_path)
    run = {"kind": "new", "step": 7, "of": 12, "say": "Setting up the services", "state": "broken",
           "direction": "on", "user": ME.pw_name, "kept": {"name": "studio", "host": "pc-x.example.org"}}
    write(root, "var/lib/vpc-setup/state.json", json.dumps(run))
    found = looked(root)
    assert found["run"]["step"] == 7 and found["kept"] == run["kept"]
    write(root, "var/lib/vpc-setup/state.json", json.dumps(run | {"state": "done"}))
    assert looked(root)["run"] is None


@pytest.mark.skipif(os.getuid() == 0, reason="root reads everything")
def test_what_this_user_may_not_read_is_left_out(tmp_path):
    root = made_pc(tmp_path)
    folder = old_bot(root)
    write(root, "etc/vpc/setup.json", "{}", 0o000)
    write(root, "var/lib/vpc-setup/state.json", "{}", 0o000)
    (root / folder.lstrip("/") / ".env").chmod(0o000)
    found = looked(root)
    assert found["installed"] is None and found["run"] is None and found["bot_says"] is None and found["bot"]


def test_the_programs_of_this_pc_are_really_asked():
    found = facts.facts()
    assert found["uid"] == os.getuid() and found["ubuntu"] and found["free_mb"] > 0
    assert set(found) >= {"desktop", "session", "bot", "claude", "gh", "linger", "ipmi", "wake", "pc_id"}
