"""The one list of PCs (contracts 30.1), and that the program starts without the file of the repository."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from vpc.common import pcs, protect

REPO = Path(__file__).resolve().parents[2]


def entry(name: str, **more) -> dict:
    return {"name": name, "host": f"pc-{name}.example.org", "system": "linux", "shared": False} | more


def write(path: Path, content) -> None:
    path.write_text(content if isinstance(content, str) else json.dumps(content))
    later = path.stat().st_mtime_ns + 1_000_000                 # a new time also on a coarse file system
    os.utime(path, ns=(later, later))


@pytest.fixture
def listed(tmp_path, monkeypatch):
    """A PC called attic whose list lies in tmp_path; nothing of this PC or of the repository is read."""
    for name in ("PCS_FILE", "AGENT", "ROOT", "SETUP", "COPY"):
        monkeypatch.setattr(pcs, name, tmp_path / name.lower())
    for name in ("VPC_AGENT_CONFIG", "VPC_ROOT_CONFIG", "PC_NAME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(pcs, "_given", None)
    monkeypatch.setattr(pcs, "_listing", None)
    path = tmp_path / "pcs.json"
    pcs.use({"pc": "attic", "host": "pc-attic.example.org", "shared": False, "origins": ["https://old.example.org"],
             "pcs": str(path)})
    return path


def test_the_list_is_read_anew_when_its_file_has_changed(listed):
    write(listed, {"origins": ["https://pc-attic.example.org"], "peers": [entry("lab", shared=True, wake="aa:bb")],
                   "others": [entry("den")]})
    assert [p.name for p in pcs.peers()] == ["lab"] and [p.name for p in pcs.others()] == ["den"]
    assert pcs.peers()[0].wake == "aa:bb" and pcs.is_shared("lab") and not pcs.is_shared("den")
    write(listed, {"peers": [entry("lab", away=True, system="windows", bot_id=7)], "others": []})
    assert pcs.others() == () and not pcs.is_shared("lab") and pcs.system_of("lab") == "windows"
    assert pcs.peers()[0].away and pcs.peers()[0].bot_id == 7
    assert pcs.by_host("pc-lab.example.org").name == "lab" and pcs.by_host("") is None


def test_this_pc_is_what_the_settings_of_the_program_say(listed):
    assert (pcs.me().name, pcs.me().host, pcs.me().shared) == ("attic", "pc-attic.example.org", False)
    assert not pcs.is_shared("attic") and not protect.is_shared("attic")


def test_no_file_is_no_other_pc_and_the_origins_of_the_settings_hold(listed):
    assert pcs.peers() == () and pcs.others() == ()
    assert pcs.origins() == ["https://old.example.org"]
    write(listed, {"origins": ["https://a.example.org", "https://pc-attic.example.org"], "peers": [entry("lab")]})
    assert pcs.origins() == ["https://a.example.org", "https://pc-attic.example.org"]
    listed.unlink()
    assert pcs.peers() == ()


@pytest.mark.parametrize("broken", ['{"peers": [{"name": "lab", "sha', "", "7", '"text"'])
def test_a_file_that_is_half_written_keeps_the_list_of_before(listed, broken):
    write(listed, {"peers": [entry("lab")]})
    assert not pcs.is_shared("lab")
    write(listed, broken)
    assert [p.name for p in pcs.peers()] == ["lab"] and not pcs.is_shared("lab")


def test_a_pc_that_nothing_names_counts_as_shared(listed):
    write(listed, {"peers": [{"name": "lab", "host": "h"}, {"host": "nameless"}, "junk"]})
    assert pcs.is_shared("lab") and pcs.is_shared("nobody") and protect.is_shared("")
    assert [p.name for p in pcs.peers()] == ["lab"] and pcs.system_of("nobody") == "linux"


def test_the_holders_of_the_token_are_the_shared_pcs_with_this_bot(listed):
    write(listed, {"peers": [entry("lab", shared=True), entry("den", shared=True, bot_id=2), entry("own")]})
    assert protect.shared_pcs() == ["lab", "den"]               # the bot of this PC is not known: all of them
    pcs.use(None)
    write(pcs.SETUP, {"form": "bot", "name": "hut", "shared": {"who": "others"}})
    assert pcs.me().name == "hut" and pcs.me().shared and protect.shared_pcs() == ["hut"]


def test_a_working_copy_without_the_key_reads_the_file_of_the_repository(listed):
    write(pcs.COPY, [entry("attic"), entry("lab", shared=True)])
    pcs.use({"pc": "attic", "host": "pc-attic.example.org", "shared": False, "origins": ["https://o.example.org"]})
    assert [p.name for p in pcs.peers()] == ["lab"] and pcs.origins() == ["https://o.example.org"]
    pcs.use({"pc": "attic", "shared": False, "pcs": str(listed)})
    assert pcs.peers() == ()                                    # with the key the file of the repository is not read


def test_the_settings_are_found_when_no_program_has_said_them(listed, tmp_path):
    pcs.use(None)
    assert pcs.me().name == "" and pcs.me().shared              # nothing says who this is
    write(pcs.ROOT, {"pc": "cellar", "host": "c.example.org", "shared": False})
    assert pcs.me().name == "cellar" and not pcs.me().shared
    write(pcs.AGENT, {"pc": "attic", "host": "a.example.org", "shared": True})
    assert pcs.me().name == "attic" and pcs.me().shared         # agent.json first


# the release

STARTS = r"""
import asyncio, json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
folder, shared = Path(sys.argv[2]), sys.argv[3] == "shared"
import vpc.root.main
from vpc.agent.app import App
from vpc.agent.areas import Areas
from vpc.common import pcs, protect, registry
from vpc.root.config import Config
assert Path(vpc.root.main.__file__).is_relative_to(sys.argv[1]) and not (Path(sys.argv[1]) / "vpc/pcs.json").exists()
(folder / "clock").write_text("0")
settings = {"pc": "attic", "host": "pc-attic.example.org", "shared": shared, "user": "u", "uid": os.getuid(),
            "owner_ids": [1], "bot_ids": [2], "origins": ["https://pc-attic.example.org"], "state_dir": str(folder / "r"),
            "clock": str(folder / "clock"), "exec": "record", "root_socket": str(folder / "root.sock")}
(folder / "root.json").write_text(json.dumps(settings))

async def run():
    core, server = await vpc.root.main.start(Config(settings, folder, True))
    areas = Areas()
    missing = {path.stem for path in (Path(sys.argv[1]) / "vpc/agent/areas").glob("[!_]*.py")} - set(areas.modules)
    assert not missing, missing
    App({"pc": "attic", "host": settings["host"], "shared": shared, "origins": settings["origins"],
         "state_dir": str(folder / "a"), "web_root": str(folder), "root_socket": settings["root_socket"]}, areas)
    assert pcs.me().name == "attic" and pcs.peers() == () and pcs.others() == ()
    assert protect.check("unit", "vpc-root", "stop", "attic")[0] == "refuse"
    ssh = protect.check("unit", "ssh.service", "stop", "attic")
    assert (ssh is not None) == shared, ssh
    assert len(registry.for_pc("attic", shared)) == len(registry.load())
    await server.close()
    for task in list(core._tasks):
        task.cancel()
    await asyncio.gather(*core._tasks, return_exceptions=True)
    print("started")

asyncio.run(run())
"""


@pytest.fixture(scope="module")
def released(tmp_path_factory):
    """Exactly the files of install.md 1, step 3, as vpc/release.py chooses them."""
    sys.path.insert(0, str(REPO / "vpc"))
    try:
        import release
    finally:
        sys.path.remove(str(REPO / "vpc"))
    base = tmp_path_factory.mktemp("opt")
    (base / "web").mkdir()
    (base / "door").write_text("")
    for rel, source in release.files(REPO, base / "web", base / "door").items():
        to = base / "vpc-root" / rel
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(source.read_bytes())
    return base / "vpc-root"


@pytest.mark.parametrize("shared", ["shared", "alone"])
def test_root_the_areas_and_the_protection_start_from_the_release_on_a_pc_of_another_name(released, tmp_path, shared):
    assert not (released / "vpc/pcs.json").exists() and (released / "vpc/common/passwords.gz").exists()
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "VPC_TEST": "1", "XDG_RUNTIME_DIR": str(tmp_path)}
    found = subprocess.run([sys.executable, "-I", "-B", "-c", STARTS, str(released), str(tmp_path), shared], env=env,
                           capture_output=True, text=True, timeout=120)
    assert found.returncode == 0 and found.stdout.splitlines()[-1] == "started", found.stderr[-3000:]
