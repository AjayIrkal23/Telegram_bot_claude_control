"""`vpc` as it is installed: the setup is /opt/vpc/install there, not /opt/vpc/vpc/install."""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "vpc"))

import release  # noqa: E402

# the command's own file sets the path, as /usr/local/bin/vpc starts it
SAID = """
import runpy, sys
cli = runpy.run_path(sys.argv[1] + "/vpc/root/cli.py", run_name="loaded")
import install.probes
install.probes.Probes.dns_left = lambda self: [{"copy": "pc-x  A  203.0.113.5"}]
print(cli["links"]())
print(cli["dns"]())
"""


def installed(tree: Path) -> Path:
    """The Python of the app and the setup, where the release puts it."""
    for to, source in release.files(REPO, tree / "no-web", tree / "no-door").items():
        if to.startswith(("vpc/", "install/")) and to.endswith(".py"):
            (tree / to).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, tree / to)
    return tree


def agent_says(path: Path, answer: dict) -> None:
    """The ctl socket of an agent that answers one question."""
    path.parent.mkdir()
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    server.listen(1)
    server.settimeout(30)

    def serve() -> None:
        with server, server.accept()[0] as conn, conn.makefile("rb") as asked:
            asked.readline()
            conn.sendall(json.dumps(answer).encode() + b"\n")

    threading.Thread(target=serve, daemon=True).start()


def test_status_finds_the_words_and_the_dns_lines_of_the_setup_in_an_installed_tree(tmp_path):
    tree = installed(tmp_path / "opt")
    agent_says(tmp_path / "vpc/ctl.sock", {"ok": {"links": 0, "why": "blocked"}})
    done = subprocess.run([sys.executable, "-I", "-B", "-c", SAID, str(tree)], capture_output=True, text=True,
                          env={**os.environ, "XDG_RUNTIME_DIR": str(tmp_path)}, timeout=60)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["0. This PC is blocked at your server.", "['pc-x  A  203.0.113.5']"]
