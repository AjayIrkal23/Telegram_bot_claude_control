"""term.history: as much of the newest as fits into one message, whatever it is made of."""
import json

import pytest
from test_term_area import type_line
from test_term_view import scenario

from vpc.agent.term.tmux import TEXT_MAX
from vpc.tests.data.term_files.terms import new, own_shell, shows, text  # noqa: F401


@pytest.mark.parametrize("line, least", [("é" * 400, 1_400), ("7" * 400, 8_000), ("\U0001f600" * 240, 1_100)])
def test_a_long_history_fits_into_one_message(tmp_path, line, least):
    """Measured as JSON: a letter takes one byte there, an é six and an emoji twelve. Plain text is not cut for them."""
    async def work(w, _):
        term = await new(w, tmp_path, cols=500, rows=5)
        await shows(w, term, "$")
        (tmp_path / "line").write_text(line)
        await type_line(w, term, "yes $(cat line) | head -9000; echo EN''D")
        await shows(w, term, "\nEND", 40)
        found = await text(w, term, 10_000)
        assert len(json.dumps(found)) <= TEXT_MAX and "\nEND" in found
        assert found.count(line) >= least and found.startswith(line)        # from a whole line on
        assert (await text(w, term, 1)).count("\n") < 10
    scenario(work)(tmp_path)
