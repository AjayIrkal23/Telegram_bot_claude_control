"""The units of vpc/systemd (install.md 1 step 7, contracts 28.6, and the lines 110, 114, 192 and 200)."""
import grp
import os
import pwd
import subprocess
from pathlib import Path

import pytest

from installfakes import Bench
from vpc.install import calls_root
from vpc.install.steps import units
from vpc.install.steps.want import want

UNITS = Path(__file__).resolve().parents[1] / "systemd"
NAMES = ["vpc-root.service", "vpc-agent.service", "claude-rc-bot.service", "vpc-setup-boot.service"]


def _lines(name: str) -> list[str]:
    return [line for line in (UNITS / name).read_text().splitlines() if line and not line.startswith(("#", "["))]


def _filled(tmp_path, monkeypatch, name: str, face_guard: bool = False) -> str:
    bench = Bench(tmp_path, monkeypatch)
    facts = {**bench.facts, "kind": "new", "face_guard": face_guard}
    w = want({"name": "girni"}, facts, bench.release)
    return units.fill(bench.release, name, w, facts)


@pytest.mark.parametrize("name", NAMES)
def test_every_unit_starts_however_often_it_failed(name):
    assert "StartLimitIntervalSec=0" in _lines(name)


def test_line_110_the_agent_has_many_files_and_its_own_plugin_list():
    lines = _lines("vpc-agent.service")
    assert "LimitNOFILE=65536" in lines
    assert "Environment=GST_REGISTRY=%h/.local/state/vpc/gstreamer.registry" in lines


def test_line_114_without_face_guard_the_agent_does_not_ask_its_port(tmp_path, monkeypatch):
    assert "Environment=FACE_GUARD_URL=" in _filled(tmp_path / "a", monkeypatch, "vpc-agent.service").splitlines()
    assert "FACE_GUARD_URL" not in _filled(tmp_path / "b", monkeypatch, "vpc-agent.service", True)


def test_line_192_the_root_service_looks_up_names_and_reaches_the_push_services():
    text = "\n".join(_lines("vpc-root.service"))
    for caged in ("IPAddressDeny", "IPAddressAllow", "PrivateNetwork", "SocketBindDeny"):
        assert caged not in text, caged
    families = [line.split("=", 1)[1].split() for line in text.splitlines()
                if line.startswith("RestrictAddressFamilies")]
    assert all({"AF_INET", "AF_INET6"} <= set(found) for found in families)


def test_line_200_the_agent_may_read_other_processes():
    text = "\n".join(_lines("vpc-agent.service"))
    for hidden in ("ProtectProc", "ProcSubset", "PrivateTmp", "TMUX_TMPDIR"):
        assert hidden not in text, hidden


def test_the_root_service_as_install_md_says_it():
    lines = _lines("vpc-root.service")
    for line in ("Description=Docketrun Assist: root service", "After=NetworkManager.service", "Restart=always",
                 "ExecStart=/usr/bin/python3 -I -B /opt/vpc/vpc/root/main.py", "RuntimeDirectory=vpc",
                 "RuntimeDirectoryPreserve=yes", "StateDirectory=vpc", "StateDirectoryMode=0700", "LogsDirectory=vpc"):
        assert line in lines, line
    assert not [line for line in lines if line.startswith(("KillMode", "Protect", "NoNewPrivileges"))]


def test_the_agent_as_install_md_says_it():
    lines = _lines("vpc-agent.service")
    for line in ("Type=notify", "WatchdogSec=20", "WatchdogSignal=SIGKILL", "TimeoutStartSec=90", "Restart=always",
                 "RestartSec=1", "KillMode=control-group", "WantedBy=default.target",
                 "ExecStart=%h/.local/share/vpc/venv/bin/python /opt/vpc/vpc/agent/main.py",
                 "Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin:/sbin:/snap/bin"):
        assert line in lines, line


def test_the_bots_unit_keeps_the_sessions(tmp_path, monkeypatch):
    text = _filled(tmp_path, monkeypatch, "claude-rc-bot.service")
    # the values of the unit that PCs ran before this package; its file left the repository with the old deploy
    for line in ("Restart=always", "RestartSec=5", "KillMode=process", "TimeoutStopSec=100", "OOMPolicy=continue"):
        assert line in text.splitlines(), line
    for line in ("User=u", "Group=u", "WorkingDirectory=/opt/vpc", "ExecReload=/bin/kill -HUP $MAINPID",
                 "EnvironmentFile=/home/u/.config/claude-rc-bot/bot.env",
                 "ExecStart=/home/u/.local/share/vpc/venv/bin/python bot.py",
                 "ExecStop=/home/u/.local/share/vpc/venv/bin/python sessions.py shutdown",
                 f"After=network-online.target user@{os.getuid()}.service"):
        assert line in text.splitlines(), line


def test_no_placeholder_is_left(tmp_path, monkeypatch):
    for n, name in enumerate(NAMES[:3]):
        text = _filled(tmp_path / str(n), monkeypatch, name)
        assert not [word for word in ("@user@", "@group@", "@uid@", "@home@", "@face_guard@") if word in text], name


def test_linger_waits_until_his_services_can_be_asked(tmp_path, monkeypatch):
    """A setup from a shell without a session (`runuser`, a server) has no bus of his until this step has made one."""
    bench = Bench(tmp_path, monkeypatch)
    ctx, waited = bench.ctx(), []

    def sleep(seconds):                             # logind starts his services behind `enable-linger`
        waited.append(seconds)
        if len(waited) == 3:
            bench.put(f"/run/user/{ctx.uid}/bus", "")
    ctx.sleep = sleep
    calls_root.call(ctx, "linger", {"on": True})
    assert len(waited) == 3


def test_systemd_reads_every_filled_in_unit(tmp_path, monkeypatch):
    home = tmp_path / "home"
    python = home / ".local/share/vpc/venv/bin/python"
    python.parent.mkdir(parents=True)
    python.symlink_to("/usr/bin/python3")
    bench = Bench(tmp_path / "bench", monkeypatch)
    me = pwd.getpwuid(os.getuid())                  # systemd warns of "nobody"
    facts = {**bench.facts, "kind": "new", "home": str(home), "user": me.pw_name,
             "group": grp.getgrgid(me.pw_gid).gr_name, "uid": me.pw_uid}
    w = want({"name": "girni"}, facts, bench.release)
    out = tmp_path / "units"
    out.mkdir()
    for name in NAMES:
        text = units.fill(bench.release, name, w, facts)
        (out / name).write_text(text.replace("%h", str(home)))
    for name in NAMES:
        user = ["--user"] if name == "vpc-agent.service" else []
        done = subprocess.run(["systemd-analyze", *user, "verify", str(out / name)], capture_output=True, text=True,
                              timeout=60)
        said = [line for line in done.stderr.splitlines() if str(out / name) in line or name in line]
        assert done.returncode == 0 and not said, (name, done.returncode, done.stderr[-800:])
