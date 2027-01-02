"""svc.system on a unit with a harmless name that takes something protected with it."""

import pytest

from vpc.tests.data.root_verbs.services import STOPS, unit
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401

NAME = "shop.service"
WITH = STOPS.replace("Id=postgresql.service", f"Id={NAME}")


@pytest.mark.parametrize("op", ["stop", "restart", "disable", "mask"])
@scenario
async def test_every_op_that_ends_it_asks_what_stops_along(lab, op):
    async with lab(shared=True, answers=unit(NAME, stops=WITH)) as it:
        error = await refused(it.verb("svc.system", {"unit": NAME, "op": op}), "need_danger")
        assert error.extra["why"] == "Databases and sites stop."
        assert ["systemctl", op, "--", NAME] not in it.argvs()


@pytest.mark.parametrize("side", ["Conflicts", "ConflictedBy"])
@pytest.mark.parametrize("op", ["start", "restart"])
@scenario
async def test_a_start_ends_what_conflicts_with_it_whoever_says_so(lab, side, op):
    """systemd ends the other one whichever of the two names the conflict."""
    shown, stops = unit(NAME, conflicts="")
    shown["out"] = shown["out"].replace(f"\n{side}=\n", f"\n{side}=NetworkManager.service\n")
    async with lab(answers=[shown, stops]) as it:
        await refused(it.verb("svc.protected", {"unit": NAME, "op": op}), "refused")
        assert ["systemctl", op, "--", NAME] not in it.argvs()
