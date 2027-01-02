"""container.op when Docker refuses or is slow: he reads what happened, not the number of the container."""

import pytest

from vpc.common.protocol import VpcError
from vpc.tests.data.root_verbs.services import BOXES, box
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401

NAME = "udpclone_postgres"
WHY = ("driver failed programming external connectivity on endpoint web: Bind for 0.0.0.0:8080 failed: port is "
       "already allocated")
# docker 29.1.3 against a daemon that refuses: `start` ends with a line that only names the container
SAID = {op: f"Error response from daemon: {WHY}\n" for op in ("start", "stop", "restart")}
SAID["start"] += f"failed to start containers: {box(NAME)}\n"


@pytest.mark.parametrize("op", SAID)
@scenario
async def test_the_reason_and_not_the_last_line(lab, op):
    fails = {"argv": ["docker", op], "rc": 1, "err": SAID[op]}
    async with lab(answers=[fails, *BOXES]) as it:
        error = await refused(it.verb("container.op", {"id": box(NAME), "op": op}), "failed")
        assert "port is already allocated" in error.msg


@scenario
async def test_a_container_that_takes_its_time(lab):
    """The app waits 90 s. Docker goes on with a stop when its client has gone, so "docker took too long" misleads."""
    async with lab(answers=BOXES) as it:
        real, waited = it.core.runner, []

        def run(argv, input=None, timeout=60, *rest):
            if argv[1] == "stop":
                waited.append(timeout)
                raise VpcError("timeout", "docker took too long.")
            return real(argv, input, timeout, *rest)

        it.core.runner = run
        error = await refused(it.verb("container.op", {"id": box(NAME), "op": "stop"}), "timeout")
        assert NAME in error.msg and "again soon" in error.msg and waited[0] < 90
