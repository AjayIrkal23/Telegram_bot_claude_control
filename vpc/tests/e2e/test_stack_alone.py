"""The stack stays on this machine: its programs reach the PCs by their names through its own front, no name leads
outside, and none of them is told an address outside. And its two PCs find each other that way (the link of contracts
27.4)."""
import contextlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import outside
import pytest
from stack import Stack

HERE = Path(__file__).resolve().parent
SETTINGS = ("root.json", "agent.json", "pcs.json", "page.json", "web/config.json", "root/peers.json")
PROBE = """
import socket
for name in ("pc.docketrun.in", "example.invalid", "192.0.2.7", "127.0.0.1"):
    try:
        print(name, *socket.getaddrinfo(name, 443, type=socket.SOCK_STREAM)[0][4][:2])
    except socket.gaierror:
        print(name, "nowhere")
"""


def test_a_name_of_the_stack_leads_to_its_front_and_every_other_nowhere(tmp_path):
    (tmp_path / "probe.py").write_text(PROBE)
    env = {**os.environ, "VPC_E2E_FRONT": "1234", "VPC_E2E_HOSTS": "pc.docketrun.in,pc-girni.docketrun.in"}
    for mode in ([], ["-I"]):
        out = subprocess.run([sys.executable, *mode, str(HERE / "alone.py"), str(tmp_path / "probe.py")],
                             env=env, capture_output=True, text=True, check=True).stdout.splitlines()
        assert out == ["pc.docketrun.in 127.0.0.1 1234", "example.invalid nowhere", "192.0.2.7 nowhere",
                       "127.0.0.1 127.0.0.1 443"]


@contextlib.contextmanager
def unstarted():
    """A stack that only starts what a test tells it to."""
    stack = Stack()
    try:
        yield stack
    finally:
        stack.stop()


def test_every_python_program_of_the_stack_is_kept_home(tmp_path):
    probe = tmp_path / "probe.py"
    probe.write_text("""
import socket
try:
    print(socket.getaddrinfo("192.0.2.7", 443)[0][4][0])
except socket.gaierror:
    print("nowhere")
""")
    with unstarted() as stack:
        stack.run("probe-x", [sys.executable, "-B", str(probe)])
        assert stack.programs["probe-x"].wait(20) == 0
        assert (stack.dir / "probe-x.log").read_text().split() == ["nowhere"]


def test_a_start_with_an_address_outside_this_pc_is_refused(tmp_path):
    program, settings, beside = tmp_path / "program.py", tmp_path / "agent.json", tmp_path / "pcs.json"
    program.write_text("")
    with unstarted() as stack:
        def refused(host: str, **env: str) -> None:
            with pytest.raises(RuntimeError, match=f"outside this PC: {host}"):
                stack.run("mercy-agent", [sys.executable, str(program)], **env)

        for said, host in (({"bot_api": "https://api.telegram.org"}, "api.telegram.org"),
                           ({"front": {"addr": "203.0.113.7:443"}}, "203.0.113.7"),
                           ({"server": {"addr": "pc.example.net:443"}}, "pc.example.net"),
                           # What the door dials with the real resolver: a name of the stand leads off this PC there.
                           ({"front": {"addr": "pc.docketrun.in:443"}}, "pc.docketrun.in"),
                           ({"front": {"addr": "docketrun.in:443"}}, "docketrun.in"),
                           ({"front": {"addr": "pc-girni.docketrun.in:443"}}, "pc-girni.docketrun.in"),
                           ({"acme": {"directory": "https://pc.docketrun.in/directory"}}, "pc.docketrun.in"),
                           ({"dns": "pc.docketrun.in:53"}, "pc.docketrun.in"),
                           # An address key holds a host, however it reads.
                           ({"server": {"addr": "mercy"}}, "mercy"), ({"bot_api": "gateway"}, "gateway"),
                           ({"push_api": "push.internal"}, "push.internal")):
            settings.write_text(json.dumps(said))
            refused(host, VPC_AGENT_CONFIG=str(settings))
        settings.write_text("{}")
        beside.write_text(json.dumps({"peers": [{"host": "pc.example.org"}]}))           # the list that lies beside it
        refused("pc.example.org", VPC_ROOT_CONFIG=str(settings))
        beside.write_text("{}")
        for value, host in (("http://192.168.29.133:11434", "192.168.29.133"), ("203.0.113.7", "203.0.113.7"),
                            ("ssh://owner@server.example.net/srv", "server.example.net"),
                            ("[2001:db8::1]:443", r"\[2001:db8::1\]"), ("example.com/path", "example.com"),
                            ("192.168.29.133/24", "192.168.29.133"), ("box:443/x", "box"), ("mercy:22", "mercy"),
                            ("(203.0.113.7)", "203.0.113.7"),
                            *((name, name) for name in (f"box.{end}" for end in "tech sh us de xyz lan local".split()))):
            refused(host, SOMEWHERE=value)
        assert not stack.programs
        settings.write_text(json.dumps({"front": {"addr": "127.0.0.1:5"}, "dns": "[::1]:53",    # what the stand writes
                                        "server": {"addr": "pc.docketrun.in:443"}}))
        stack.run("stays-x", [sys.executable, str(program)], A="http://127.0.0.1:5/x", B="unix:path=/run/x,guid=ab",
                  C="pc.docketrun.in,pc-girni.docketrun.in", D=":0", E=str(tmp_path / "screen.jsonl"), F="[::1]:80",
                  G="web/tg/index.html", VPC_AGENT_CONFIG=str(settings))
        assert stack.programs["stays-x"].wait(20) == 0


@pytest.mark.skipif(not shutil.which("go"), reason="the front and the door are built with Go")
def test_no_program_of_the_stack_has_an_address_outside_this_pc(monkeypatch):
    planted = ("proxy.example.com", "203.0.113.7")                  # what the shell of whoever runs it may hold
    monkeypatch.setenv("HTTPS_PROXY", f"http://{planted[0]}:3128")
    monkeypatch.setenv("SOME_SERVER", planted[1])
    with Stack(joined=True) as stack:
        wanted, programs = {program.pid for program in stack.programs.values()}, {}
        parents = {}
        for proc in Path("/proc").glob("[0-9]*"):
            with contextlib.suppress(OSError):
                parents[int(proc.name)] = int((proc / "stat").read_text().rsplit(")", 1)[1].split()[1])
        for pid in parents:
            above = pid
            while above > 1 and above not in wanted:
                above = parents.get(above, 1)
            if above in wanted:
                with contextlib.suppress(OSError):
                    programs[pid] = Path(f"/proc/{pid}/environ").read_text(errors="replace").split("\0")
        assert len(programs) >= 7                                       # the front; each PC's root, agent and door
        said = [line.partition("=")[2] for env in programs.values() for line in env]
        read = [path for pc in stack.pcs.values() for name in SETTINGS if (path := pc.dir / name).is_file()]
        assert len(read) == 2 * len(SETTINGS)
        said += [path.read_text() for path in read]
        assert not [address for address in planted for text in said if address in text]
        assert not [host for text in said for host in outside.found(text)]


@pytest.mark.skipif(not shutil.which("go"), reason="the front and the door are built with Go")
def test_the_two_pcs_of_the_stack_find_each_other_through_its_front():
    with Stack(joined=True) as stack:
        for name, other in (("mercy", "girni"), ("girni", "mercy")):
            stack.wait(lambda: [(row["name"], row["online"]) for row in stack.pcs[name].chat("peers")["rows"]]
                       == [(other, True)], f"the link of {name} to {other}", 40)
