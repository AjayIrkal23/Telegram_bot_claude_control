"""The two checks that close `test_talk_ends.py` are run here on what they have to refuse, and the build of the page
with which each world starts. No world is started."""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from talk_faults import check_files, check_log  # noqa: E402
from talk_world import WEB, build_page  # noqa: E402


@pytest.mark.skipif(not (WEB / "node_modules/.bin/vite").exists(), reason="the page is built with the web's Vite")
def test_a_stand_builds_its_page_while_another_build_runs(tmp_path):
    """Vite refuses a second build of a project while one runs; two stands may start in the same second."""
    page = tmp_path / "page"
    locks = page / "node_modules/.vite/lock"
    locks.mkdir(parents=True)
    (page / "package.json").write_text("{}")
    (page / "index.html").write_text("<title>a page</title>")
    # the lock of a build that runs, with this test as its process
    (locks / "other.json").write_text(json.dumps(
        {"command": "build", "root": str(page), "configFile": None, "mode": "production", "pid": os.getpid()}))
    build_page(tmp_path / "out", page)
    assert "a page" in (tmp_path / "out/index.html").read_text()


def answer(opened: int, closed: int) -> dict:
    close = {"ev": "talk_close", "detail": {"seconds": 3, "why": "ended"}}
    return {"ok": True, "data": {"rows": [{"ev": "talk_open", "detail": {}}] * opened + [close] * closed}}


def test_the_log_has_both_lines_of_each_conversation():
    check_log(answer(15, 15))
    check_log(answer(16, 15))           # the agent that was killed wrote no end
    for opened, closed in ((0, 15), (14, 15), (17, 15)):
        with pytest.raises(AssertionError):
            check_log(answer(opened, closed))


def test_a_second_of_sound_without_a_head_is_refused(tmp_path):
    for number in range(21):
        (tmp_path / f"{number}.log").write_text("a line\n")
    for name in ("bin/door", "web/app.js", "tmp/profile/Metrics.pma"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(bytes(40_000))
    (tmp_path / "tmp/profile/History").write_bytes(b"SQLite format 3\0" + bytes(40_000))
    check_files([tmp_path])
    for name in ("child.log", "tmp/profile/blob"):
        (tmp_path / name).write_bytes(bytes(32_000))
        with pytest.raises(AssertionError, match="could hold sound"):
            check_files([tmp_path])
        (tmp_path / name).unlink()
