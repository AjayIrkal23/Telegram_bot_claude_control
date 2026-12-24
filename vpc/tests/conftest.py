"""What several packages' tests share."""
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

CONF = Path(__file__).resolve().parents[1] / "common" / "term.tmux.conf"


@pytest.fixture
def tmux():
    """(argv prefix, env) of a tmux server of the test's own, with the app's config; killed afterwards. Always a
    socket in a fresh folder, never the owner's `claude-rc`."""
    folder = tempfile.mkdtemp(prefix="vpct")          # short: a socket path holds 107 bytes
    argv = [shutil.which("tmux"), "-u", "-S", f"{folder}/s", "-f", str(CONF)]
    env = {"HOME": folder, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TERM": "xterm-256color"}
    yield argv, env
    subprocess.run([*argv, "kill-server"], env=env, capture_output=True, timeout=10)
    shutil.rmtree(folder, ignore_errors=True)
