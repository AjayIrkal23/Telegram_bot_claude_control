"""deploy.sh run for real: it says what to do instead, ends with 1 and touches nothing, on a PC that is set up and on one that is not."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("deploy.sh")
# whatever it could copy or restart with: each call is written down
TOOLS = ("ssh", "rsync", "scp", "systemctl", "sudo", "git", "pip", "python", "apt")


@pytest.mark.parametrize("set_up", [True, False])
def test_it_says_what_to_do_instead_and_touches_nothing(tmp_path, set_up):
    here, tools, called = tmp_path / "a folder", tmp_path / "tools", tmp_path / "called"
    here.mkdir()
    tools.mkdir()
    for name in TOOLS:
        (tools / name).write_text(f'#!/bin/sh\necho {name} >> "{called}"\n')
        (tools / name).chmod(0o755)
    shutil.copy(SCRIPT, here / "deploy.sh")
    (here / ".env").write_text("PCS=mercy,girni=u@h:bot\n")
    before = {p.name: p.read_bytes() for p in here.iterdir()}
    marker = tmp_path / "setup.json"
    if set_up:
        marker.write_text("{}")
    env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "VPC_SETUP": str(marker)}

    done = subprocess.run([str(here / "deploy.sh")], env=env, cwd=tmp_path, capture_output=True, text=True, timeout=10)

    assert done.returncode == 1 and done.stderr == ""
    assert ("runs from /opt/vpc" in done.stdout) is set_up and ("sudo vpc setup --back" in done.stdout) is set_up
    assert "nothing was touched" in done.stdout
    assert not called.exists() and {p.name: p.read_bytes() for p in here.iterdir()} == before
