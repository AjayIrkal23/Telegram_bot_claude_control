"""A terminal that has ended is fetched again after the lock: the app empties its picture then and attaches anew after the unlock."""
from test_agent_core_world import eventually
from test_term_view import scenario

from vpc.tests.data.term_files.terms import clients, new, view


@scenario
async def test_one_that_has_ended_shows_itself_again_after_lock_and_unlock(w, tmp_path):
    term = await new(w, tmp_path)
    first = await view(w, term)
    await first.key(b"echo why-$((6*7)); exit 3\r")
    await eventually(lambda: first.last("exit"), 5)
    w.root.event("lock_all")
    await eventually(lambda: first.over and clients(w) == 0)
    w.b = await w.browser(unlocked=True)
    again = await view(w, term)
    await again.sees(b"why-42")
    await eventually(lambda: again.last("exit"), 5)
    assert again.last("exit") == {"t": "exit", "status": 3} and not again.over
    await again.close()
