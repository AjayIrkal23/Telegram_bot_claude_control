"""What a search leaves of a list is one rule in two languages: the PC searches with it, the page narrows its last list
with it while the answer is on its way (web/src/areas/system/fits.ts). The table of cases is read by both tests."""
import json
from pathlib import Path

import pytest

from vpc.agent.system import procs, services

CASES = json.loads((Path(__file__).parents[1] / "web/src/areas/system/fits.cases.json").read_text())


@pytest.mark.parametrize("case", CASES["programs"], ids=lambda case: f"{case['q']}-{case['row']['name']}")
def test_a_program_fits_as_on_the_page(case):
    assert procs.fits(case["row"], case["q"]) is case["fits"]


@pytest.mark.parametrize("case", CASES["services"], ids=lambda case: f"{case['q']}-{case['state']}-{case['row']['unit']}")
def test_a_service_fits_as_on_the_page(case):
    assert services.fits(case["row"], case["q"], case["state"] or None) is case["fits"]
