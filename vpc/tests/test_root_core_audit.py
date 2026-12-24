"""The audit log: a chain that shows every change, and that a cut line or a full disk does not break."""

import errno
import json
import os

import pytest

from vpc.root.audit import Audit
from vpc.tests.fixtures.rootparts import clock  # noqa: F401


@pytest.fixture
def log(tmp_path, clock):
    return lambda: Audit(tmp_path / "log", "mercy", clock)


def lines(audit) -> list[dict]:
    return [json.loads(line) for path in audit._files() for line in path.read_bytes().split(b"\n") if line]


def test_the_chain_goes_on_over_restarts_and_months(log, clock):
    first = log()
    first.write("start")
    first.write("act", {"act": "net.wifi.radio", "args": {"on": False}}, "dev1")
    clock.set(40 * 86400)
    second = log()
    second.write("start")
    assert len(second._files()) == 2
    assert [line["seq"] for line in lines(second)] == [1, 2, 3]
    assert second.verify() == {"ok": True, "lines": 3, "cut": 0, "broken": None}


@pytest.mark.parametrize(
    "change",
    [
        lambda t: t.replace(b"dev1", b"dev2"),
        lambda t: t.split(b"\n", 1)[1],
        lambda t: b"\n".join(t.split(b"\n")[:1] + t.split(b"\n")[2:]),
        lambda t: t[:-20] + b"\n",
    ],
)
def test_a_changed_or_missing_line_shows(log, change):
    audit = log()
    for number in range(4):
        audit.write("use", {"act": "files.mkdir", "args": {"path": f"/tmp/{number}"}}, "dev1")
    path = audit._files()[0]
    path.write_bytes(change(path.read_bytes()))
    result = audit.verify()
    if result["ok"]:  # only the oldest lines may be gone
        assert lines(audit)[0]["seq"] == 2
    else:
        assert result["broken"]


def test_a_line_cut_by_a_power_loss_does_not_break_the_chain(log):
    audit = log()
    audit.write("start")
    audit.write("off")
    path = audit._files()[0]
    path.write_bytes(path.read_bytes()[:-30])
    again = log()
    again.write("start")
    again.write("on")
    assert again.verify() == {"ok": True, "lines": 4, "cut": 1, "broken": None}
    assert [row["ev"] for row in again.rows(None, 10)["rows"]] == ["on", "start", "start"]


def test_a_full_disk_delays_lines_and_loses_none(log, monkeypatch):
    from vpc.root import audit as module

    audit = log()
    audit.write("start")
    real, room = os.write, [40]

    def write_some(fd, data):
        if not room[0]:
            raise OSError(errno.ENOSPC, "No space left on device")
        count, room[0] = min(len(data), room[0]), 0
        return real(fd, data[:count])

    monkeypatch.setattr(module.os, "write", write_some)
    audit.write("act", {"act": "rfiles.delete", "args": {"items": ["/a"]}})
    audit.write("off")
    monkeypatch.undo()
    audit.write("on")
    assert [line["ev"] for line in lines(audit)] == ["start", "act", "off", "on"]
    assert audit.verify()["ok"] and audit.verify()["cut"] == 0


def test_no_secret_and_no_text_in_a_line(log):
    audit = log()
    audit.write(
        "act",
        {
            "act": "rfiles.write",
            "args": {"path": "/etc/x", "text": "CONTENT", "secret": "GEHEIM", "items": ["a" * 500] * 9},
        },
    )
    audit.write("use", {"act": "net.proxy.set", "args": {"http": "http://me:GEHEIM@proxy:3128"}})
    raw = b"".join(p.read_bytes() for p in audit._files())
    assert b"CONTENT" not in raw and b"GEHEIM" not in raw
    items = lines(audit)[0]["detail"]["args"]["items"]
    assert len(items) == 5 and len(items[0]) == 200


def test_a_huge_detail_is_cut_and_a_strange_event_refused(log):
    audit = log()
    audit.write("use", {"act": "settings.set", "args": {str(n): "x" * 100 for n in range(1000)}})
    assert lines(audit)[0]["detail"] == {"act": "settings.set", "cut": True}
    with pytest.raises(ValueError):
        audit.write("unlocked by magic")


def test_rows_come_newest_first_in_pages(log):
    audit = log()
    for number in range(30):
        audit.write("use", {"act": "files.mkdir", "args": {"path": "/x" * 90}}, f"d{number}")
    page = audit.rows(None, 10)
    assert [r["seq"] for r in page["rows"]] == list(range(30, 20, -1)) and page["more"]
    assert set(page["rows"][0]) == {"seq", "ts", "device", "ev", "detail"}
    last = audit.rows(4, 10)
    assert [r["seq"] for r in last["rows"]] == [3, 2, 1] and not last["more"]
