"""The agent of the PC in the end-to-end test of talking: the real one (`vpc/agent/main.py`), with two things changed
in its own process. A virtual device counts as real here, and only here. And the program of a conversation is started
through `talk_child_run.py`, which looks nothing up on a real network."""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0] = str(HERE.parents[2])

import pulsectl  # noqa: E402

from vpc.agent.areas import talk  # noqa: E402
from vpc.agent.devices import talk as devices  # noqa: E402


def private() -> None:
    """Ends the agent before it can play a tone or change a volume when its sound server is not the test's own: for
    itself, and for the programs that it starts (the `env` of its settings)."""
    server = os.environ["PULSE_SERVER"]
    env = {**os.environ, **json.loads(Path(os.environ["VPC_AGENT_CONFIG"]).read_text())["env"]}
    with pulsectl.Pulse("vpc-talk-check") as pulse:
        sinks = {one.name for one in pulse.sink_list()}
    said = subprocess.run(["pactl", "info"], env=env, capture_output=True, text=True, check=True, timeout=10).stdout
    if (env["PULSE_SERVER"] != server or f"Server String: {server}" not in said.splitlines()
            or not server.startswith(f"unix:{os.environ['XDG_RUNTIME_DIR']}/")
            or not sinks <= {"speaker", "room", "voice", "ear", "out"}):
        sys.exit(f"not the test's own sound server ({server}): the agent does not start")


private()
devices.real = lambda one: one.name in ("speaker", "mic")
talk.PROGRAM = HERE / "talk_child_run.py"

from vpc.agent import main  # noqa: E402

main.main()
