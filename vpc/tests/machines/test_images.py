"""What images/provision.sh puts into an image, its last step run in bash with a made-up apt."""
import shlex
import subprocess
from pathlib import Path

import pytest

SCRIPT = (Path(__file__).resolve().parent / "images/provision.sh").read_text()
STEP = SCRIPT[SCRIPT.index('step "what the setup would install'):SCRIPT.index('step "done"')]
FETCH = "install --download-only --no-upgrade python3-venv"


@pytest.mark.parametrize("older, then", [
    ("Inst python3-pkg-resources [68.1-1] (68.1-2 Ubuntu [all])\n", ["install --only-upgrade python3-pkg-resources"]),
    ("", []),
])
def test_an_image_keeps_nothing_that_the_setup_would_have_to_upgrade(older, then):
    said = f"Inst python3-venv (3.14-1 Ubuntu [amd64])\n{older}Conf python3-venv (3.14-1 Ubuntu [amd64])\n"
    stubs = f'step() {{ :; }}\napt_() {{ echo "$@"; }}\napt-get() {{ printf %s {shlex.quote(said)}; }}\n'
    ran = subprocess.run(["bash", "-euo", "pipefail", "-c", f"{stubs}PACKAGES=python3-venv\n{STEP}"],
                         capture_output=True, text=True, check=True)
    assert ran.stdout.splitlines() == [FETCH, *then]
