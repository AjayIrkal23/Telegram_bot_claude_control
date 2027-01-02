"""The settings, the areas and the once-a-second look of vpc-root: what goes wrong there falls to the strict side."""

import errno
import json
import os
import stat
import threading
from types import SimpleNamespace

import pytest

from vpc.root import areas, bottoken, config, job, jobs, runner
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve

REAL = {
    "pc": "mercy",
    "host": "pc.docketrun.in",
    "shared": False,
    "user": "tester",
    "uid": os.getuid(),
    "owner_ids": [1],
    "bot_ids": [2],
    "origins": ["https://pc.docketrun.in"],
}
OF_A_TEST = {
    "state_dir": "/tmp/x",
    "root_socket": "/tmp/x.sock",
    "clock": "/tmp/clock",
    "tg_public_key": "00" * 32,
    "bot_api": "http://127.0.0.1:1",
    "push_api": "http://127.0.0.1:2",
    "exec": "record",
    "fixtures": "/tmp/f",
}


def test_as_root_there_is_no_test_mode_and_no_key_of_it_counts(tmp_path, monkeypatch):
    """With one of them, whoever can set a variable or a line would choose the key that Telegram's proofs are checked
    against, the clock, or that nothing is really run."""
    monkeypatch.setattr(config, "CONFIG", str(tmp_path / "root.json"))
    (tmp_path / "root.json").write_text(json.dumps({**REAL, **OF_A_TEST}))
    monkeypatch.setenv("VPC_TEST", "1")
    monkeypatch.setenv("VPC_ROOT_CONFIG", str(tmp_path / "another.json"))
    monkeypatch.setattr(config.os, "geteuid", lambda: 0)
    found = config.load()
    assert found.test is False and found.record is False and found.clock_file is None and found.fixtures is None
    assert found.telegram_key == config.TELEGRAM_KEY and found.bot_api == config.TELEGRAM_API
    assert found.push_api == "" and found.socket == "/run/vpc/root.sock" and str(found.code) == "/opt/vpc"
    assert [str(p) for p in (found.state_dir, found.run_dir, found.log_dir)] == [
        "/var/lib/vpc",
        "/run/vpc",
        "/var/log/vpc",
    ]


@pytest.mark.parametrize("value", [0, -1, 25, 10**9, "8", 4.5, True, None, [4], float("inf")])
def test_a_switch_that_makes_no_sense_is_the_one_of_the_contract(value):
    found = config.switches({"unlock_hours": value, "danger_minutes": value, "updates": value}, False)
    assert found["unlock_hours"] == 4 and found["updates"] == "list_only"
    assert found["danger_minutes"] == (value if type(value) is int and 0 <= value <= 1440 else 0)
    assert config.switches({"unlock_hours": 24}, False)["unlock_hours"] == 24


@pytest.mark.parametrize("value, shared", [(False, False), (True, True), ("no", True), (0, True), (None, True)])
def test_a_pc_is_shared_unless_it_says_plainly_that_it_is_not(tmp_path, value, shared):
    assert config.Config({**REAL, "shared": value}, tmp_path, False).shared is shared


def test_an_area_that_breaks_is_left_out_and_he_can_still_lock(tmp_path, monkeypatch, capfd):
    (tmp_path / "zzbroken.py").write_text("raise RuntimeError('GEHEIM')\n")
    monkeypatch.setattr(areas, "__path__", [*areas.__path__, str(tmp_path)])
    found = areas.load()
    assert found.broken == ["zzbroken"] and {"vpc.lock_all", "vpc.off", "vpc.devices.remove"} <= set(found.verbs)
    said = capfd.readouterr().err
    assert "zzbroken could not be loaded: RuntimeError" in said and "GEHEIM" not in said


@pytest.mark.parametrize("act, why", [("vpc.off", "there twice"), ("files.mkdir", "no root action")])
def test_an_area_cannot_take_an_action_over(tmp_path, monkeypatch, act, why):
    (tmp_path / f"zz{act[:3]}.py").write_text(f"VERBS = {{{act!r}: None}}\n")
    monkeypatch.setattr(areas, "__path__", [*areas.__path__, str(tmp_path)])
    with pytest.raises(ValueError, match=why):
        areas.load()


@scenario
async def test_one_part_that_breaks_does_not_keep_the_others_from_ending_what_is_theirs(lab, monkeypatch, capfd):
    async with lab() as it:
        phone = await it.ready()

        def boom():
            raise RuntimeError("GEHEIM")

        monkeypatch.setattr(it.core.sessions, "sweep", boom)
        await it.core.changes.start("count", "Restart", 10)
        it.pass_time(11)
        await it.settle(lambda: any(e.get("state") == "applying" for e in it.events))
        assert phone.sid and "GEHEIM" not in capfd.readouterr().err


@scenario
async def test_a_new_pin_at_the_pc_locks_every_device(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.admin("pin", new_pin="739154")
        assert (await it.op("check", sid=phone.sid))["unlocked"] is False
        await refused(phone.unlock(), "wrong_pin")
        assert it.audit("lock_all")[-1]["detail"] == {"why": "sudo vpc pin"}
        assert PIN not in json.dumps(it.audit()) and "739154" not in json.dumps(it.audit())


@pytest.mark.parametrize("cmd", ["lock_all", "off"])
@scenario
async def test_a_browser_that_is_still_asking_is_sent_away_by_lock_everything(lab, cmd):
    """He locks because something is wrong: what waits at the door then must not be let in with an older number."""
    async with lab() as it:
        phone, new = await it.ready(), await Asking(it).ask()
        await it.settle(lambda: any("wants to control" in text for text in it.telegram.texts()))
        await it.admin(cmd, root=False)
        assert {"event": "web_result", "req": new.offer["req"], "approved": False, "device": None} in it.events
        if cmd == "off":
            await it.admin("on")
            await phone.auth()
        await phone.unlock()
        await refused(approve(phone, new.number), "not_found")
        await it.settle(lambda: any(method == "deleteMessage" for method, _ in it.telegram.calls))


# jobs and commands


@scenario
async def test_the_note_of_a_job_with_its_arguments_is_for_root_alone(lab):
    async with lab() as it:
        made = await it.core.context(None, "pkg.apt.refresh").job("Refresh", ["apt-get", "update"])
        path = it.core.config.run_dir / "jobs" / f"{made['id']}.json"
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


@scenario
async def test_a_job_whose_note_does_not_fit_on_the_disk_any_more_is_still_found_again(lab, monkeypatch):
    """The note is written once more at a cancel, and /run may be full by then."""
    async with lab() as it:
        made = await it.core.context(None, "pkg.apt.refresh").job("Refresh", ["apt-get", "update"])

        def half(note, file):
            file.write(json.dumps(note)[:20])
            file.flush()
            raise OSError(errno.ENOSPC, "No space left on device")

        with monkeypatch.context() as full:
            full.setattr(jobs.json, "dump", half)
            with pytest.raises(OSError):
                it.core.jobs._write_note(it.core.jobs._all[made["id"]])
        await it.again()
        assert [found["id"] for found in it.core.jobs.all()] == [made["id"]]


@scenario
async def test_a_job_whose_note_cannot_be_read_leaves_no_file_behind(lab):
    """/run/vpc/jobs lies in memory, and nobody else ever looks at these files."""
    it = lab()
    folder = it.folder / "state" / "run" / "jobs"
    folder.mkdir(parents=True)
    for kind in ("json", "out", "rc", "pid"):
        (folder / f"j000000000001.{kind}").write_text("{")
    async with it:
        assert it.core.jobs.all() == [] and list(folder.iterdir()) == []


def test_the_note_of_a_job_names_only_functions_of_ours():
    assert job.named("vpc.common.files.jobs:parse")
    for name in ("os:system", "os.path:join", "vpc.common.files.jobs:nothing", "", "x"):
        assert job.named(name) is None


def test_another_bot_leaves_the_settings_unread_by_others_at_every_moment(tmp_path):
    """root.json holds the join secret of the server. The thread stands for another login of this PC that watches."""
    path, over, open_to_all = tmp_path / "root.json", threading.Event(), []
    path.write_text(json.dumps({"bot_ids": [1], "server": {"join": "SECRET"}}))
    path.chmod(0o600)

    def watch():
        while not over.is_set():
            for name in os.listdir(tmp_path):
                try:
                    if os.stat(tmp_path / name).st_mode & 0o044:
                        open_to_all.append(name)
                except FileNotFoundError:
                    pass
    looker, before = threading.Thread(target=watch), os.umask(0o022)      # the umask that systemd gives a service
    looker.start()
    try:
        for number in range(300):
            bottoken._other_bot(SimpleNamespace(config=SimpleNamespace(path=path, bot_ids=[1])), number)
    finally:
        over.set()
        looker.join()
        os.umask(before)
    assert open_to_all == []
    assert json.loads(path.read_text()) == {"bot_ids": [299], "server": {"join": "SECRET"}}
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_a_recorded_command_says_that_there_was_input_and_not_which(tmp_path):
    given = config.Config({**REAL, "state_dir": str(tmp_path), "exec": "record"}, tmp_path, True)
    runner.Runner(given)(["chpasswd"], input="user:GEHEIM")
    assert json.loads((tmp_path / "exec.log").read_text()) == {"argv": ["chpasswd"], "stdin": True}
