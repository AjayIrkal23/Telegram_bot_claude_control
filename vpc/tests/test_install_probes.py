"""How a line of the last page is tried on this PC (probes.py, screenprobe.py)."""
import hashlib
import json
import os
import socket
import subprocess
import time

from test_install_world import HOME, ME, TOKEN, fake, made_pc, write  # noqa: F401 - `fake` is a fixture

from vpc.install import calls_user, reach, verify
from vpc.install.probes import CERT, FOREIGN, TAKEN, Probes
from vpc.screen import frames

PID = 4321
SERVICE = {"systemctl show -p MainPID": str(PID), "systemctl is-active vpc-root": "active",
           "systemctl --user is-active vpc-agent": "active"}


class Says:
    """`subprocess.run`: what each command says, by how it begins."""

    def __init__(self, **more):
        self.says, self.asked = SERVICE | more, []

    def __call__(self, argv, **_):
        line = " ".join(argv)
        self.asked.append(line)
        for start, out in self.says.items():
            if line.startswith(start) and out is not None:
                return subprocess.CompletedProcess(argv, 0, out, "")
        return subprocess.CompletedProcess(argv, 1, "", "")


def pc(tmp_path, **setup):
    root = made_pc(tmp_path / "pc")
    write(root, "etc/vpc/setup.json", json.dumps({"user": ME.pw_name, "build": "1", "form": "app"} | setup))
    write(root, f"{HOME}/.config/vpc/agent.json", json.dumps(
        {"host": "pc.example.org", "front": {"addr": "pc.example.org:443", "key": "k", "cert_sha256": "0" * 64}}))
    return root


def alive(root, **more):
    write(root, f"{HOME}/.local/state/claude-rc-bot/alive.json",
          json.dumps({"pid": PID, "at": time.time(), "state": "ok"} | more))


def bot_env(root):
    write(root, f"{HOME}/.config/claude-rc-bot/bot.env", f"TELEGRAM_BOT_TOKEN={TOKEN}\nALLOWED_USER_IDS=7\n", 0o600)
    write(root, "etc/systemd/system/claude-rc-bot.service",
          f"[Service]\nWorkingDirectory={HOME}\nEnvironmentFile={HOME}/.config/claude-rc-bot/bot.env\n")


def test_the_bot_line_says_what_is_wrong_with_the_bot(tmp_path, fake):
    root = pc(tmp_path)
    bot_env(root)
    look = Probes(root, run=Says())
    alive(root)
    assert look.bot() == ("works", "")
    alive(root, state="webhook")
    assert look.bot() == ("fails", TAKEN.format("Telegram"))
    alive(root, state="foreign")
    assert look.bot() == ("fails", FOREIGN)
    alive(root, state="token")
    assert look.bot()[0] == "fails"
    fake.revoked.add(TOKEN)
    alive(root)
    assert look.bot()[0] == "fails"


def test_the_services_show_their_last_line_when_they_do_not_run(tmp_path):
    root = pc(tmp_path)
    look = Probes(root, run=Says(), ask=lambda sock, message: {"ok": True, "data": {}})
    assert look.root_service() == ("works", "") and look.agent_service() == ("works", "")
    down = Says(**{"systemctl is-active vpc-root": "failed", "journalctl -u vpc-root": "first\nit died"})
    assert Probes(root, run=down).root_service() == ("fails", "it died")

    def silent(sock, message):
        raise OSError("no socket")
    assert Probes(root, run=Says(), ask=silent).agent_service()[0] == "fails"


def test_the_server_line_of_the_end_page(tmp_path, monkeypatch):
    root, said = pc(tmp_path), []
    now = [1000.0]

    def link(*args):
        said.append(args)
        return result
    monkeypatch.setattr(reach, "link", link)
    up = Probes(root, run=Says(), ask=lambda *_: {"ok": {"up": True}})
    assert up.front() == ("works", "") and said == []
    down = Probes(root, run=Says(), ask=lambda *_: {}, clock=lambda: now[0])
    result = {"state": "down"}
    assert down.front() == ("fails", reach.DOWN.format("pc.example.org"))
    assert down.front()[0] == "fails" and len(said) == 1          # one look in 30 seconds
    for result, want in (({"state": "ok"}, "waits"), ({"state": "cert"}, "fails"),
                         ({"state": "refused", "why": "full"}, "fails")):
        now[0] += 31
        state, why = down.front()
        assert state == want
    assert why == reach.REFUSED["full"]


def test_the_certificate_and_the_page(tmp_path, monkeypatch):
    root = pc(tmp_path)
    look = Probes(root, run=Says())
    monkeypatch.setattr(reach, "get", lambda host, path, verified=True: (200, b"ok\n"))
    assert look.cert() == ("works", "")
    monkeypatch.setattr(reach, "get", lambda host, path, verified=True: (502, b""))
    assert look.cert() == ("fails", CERT)
    monkeypatch.setattr(reach, "config_of", lambda host, verified=True: None)
    assert look.page() == ("fails", "The page does not answer.")
    monkeypatch.setattr(reach, "config_of", lambda host, verified=True: {"build": "0"})
    assert look.page()[1] == "The page is of version 0, not 1."
    write(root, "usr/bin/google-chrome", "a real program")
    started = Says(**{"systemd-run --user": '<html data-started="1">'})
    monkeypatch.setattr(reach, "config_of", lambda host, verified=True: {"build": "1"})
    assert Probes(root, run=started).page() == ("works", "")
    assert Probes(root, run=Says()).page() == ("fails", "The page loads but does not start.")


def test_the_check_inside_a_run_expects_the_build_that_the_run_has_put_in(tmp_path, monkeypatch):
    """setup.json gets the new build in the last step. Seen in the test machine: every update said "The page is of
    version <new>, not <old>." and was put back."""
    root = pc(tmp_path)                                                                 # setup.json: build 1
    write(root, "usr/bin/google-chrome", "a real program")
    monkeypatch.setattr(reach, "config_of", lambda host, verified=True: {"build": "2"})
    started = Says(**{"systemd-run --user": '<html data-started="1">'})
    monkeypatch.setattr(verify, "make", lambda: Probes(root, run=started))
    now = [0]
    user = calls_user.User({"home": HOME, "root": str(root), "user": ME.pw_name, "uid": ME.pw_uid},
                           sleep=lambda s: now.__setitem__(0, now[0] + s), clock=lambda: now[0])
    wanted = {"id": "page", "seconds": 1}
    assert calls_user.check(user, wanted | {"build": "2"}) == {"state": "works", "why": ""}
    assert calls_user.check(user, wanted)["why"] == "The page is of version 2, not 1."


def test_the_lines_for_the_dns_come_with_the_account_and_go_when_they_stand(tmp_path, monkeypatch):
    root = pc(tmp_path)
    monkeypatch.setattr(socket, "gethostbyname", lambda host: "203.0.113.7" if host == "pc.example.org" else "")
    assert Probes(root, run=Says()).dns_left() == []                       # no certificate yet, so no account
    write(root, f"{HOME}/.local/state/vpc/certs/acme_account+url", "https://acme.example/acct/1")
    rows = Probes(root, run=Says()).dns_left()
    assert [one["copy"] for one in rows] == ["pc  A  203.0.113.7", 'pc  CAA  0 issue "letsencrypt.org; '
                                             'validationmethods=tls-alpn-01; accounturi=https://acme.example/acct/1"']
    assert all(one["copy"] in one["text"] for one in rows)
    write(root, "etc/vpc/page.json", json.dumps({"caa": True}))
    assert Probes(root, run=Says()).dns_left() == []


def test_without_a_browser_the_page_is_compared_file_by_file(tmp_path, monkeypatch):
    root = pc(tmp_path)
    monkeypatch.setattr(reach, "config_of", lambda host, verified=True: {"build": "1"})
    write(root, "opt/vpc/release.json", json.dumps({"files": {"web/assets/a.js": hashlib.sha256(b"a").hexdigest()}}))
    served = {"/": (200, b'<script src="/assets/a.js">'), "/assets/a.js": (200, b"a")}
    monkeypatch.setattr(reach, "get", lambda host, path, verified=True: served[path])
    assert Probes(root, run=Says()).page() == ("works", "")
    served["/assets/a.js"] = (200, b"b")
    assert Probes(root, run=Says()).page()[1] == "The page is not the one of this version: assets/a.js."


MONITORS = "Monitors: 1\n 0: +*DP-0 1920/600x1080/340+0+0  DP-0\n"
def child_says() -> bytes:
    """What the real child writes first: a message about the screen, then the picture (vpc/screen/frames.py)."""
    reading, writing = os.pipe()
    out = frames.Out(writing, lambda: None)
    out.say({"t": "screen", "w": 640})
    out.put(frames.VIDEO, b"abc")
    out.close(5)
    os.close(writing)
    with os.fdopen(reading, "rb") as stream:
        return stream.read()


def screen_pc(tmp_path, child: str):
    root = pc(tmp_path)
    write(root, "opt/vpc/vpc/screen/main.py", child)
    env = {"data": ["XDG_SESSION_TYPE=x11", "DISPLAY=:1", "XAUTHORITY=/x", "SECRET=no"]}
    return Probes(root, run=Says(**{"busctl": json.dumps(env), "env XDG_SESSION_TYPE=x11 DISPLAY=:1": MONITORS}))


def test_the_screen_line_waits_for_one_picture_of_a_child_that_only_looks(tmp_path):
    seen = tmp_path / "config.json"
    child = (f"import sys,pathlib\npathlib.Path({str(seen)!r}).write_text(sys.stdin.readline())\n"
             f"sys.stdout.buffer.write({child_says()!r});sys.stdout.flush()\nsys.stdin.read()\n")
    assert screen_pc(tmp_path, child).screen() == ("works", "")
    told = json.loads(seen.read_text())
    assert told["view_only"] and not told["notice"] and told["monitor"] == "DP-0" and told["codecs"] == ["jpeg"]


def test_a_screen_child_that_dies_says_its_last_line(tmp_path):
    child = "import sys\nsys.stderr.write('no display here\\n')\n"
    assert screen_pc(tmp_path, child).screen() == ("fails", "no display here")


def test_without_a_desktop_session_the_screen_line_waits(tmp_path):
    root = pc(tmp_path)
    assert Probes(root, run=Says()).screen()[0] == "waits"
