"""The parts of vpc/tests/real that can be proven anywhere: what is written down for a PC, the way back of a change,
the list that is asked with him, and that root_run.py does nothing by itself. The tests of vpc/tests/real themselves
run only on a real PC."""
import json
import subprocess
from pathlib import Path

import pytest

from vpc.tests.machines import table
from vpc.tests.real import book, hands, with_him

ROOT_RUN = Path(__file__).resolve().parents[1] / "real" / "root_run.py"


@pytest.fixture
def written(tmp_path, monkeypatch):
    monkeypatch.setattr(book, "OUT", tmp_path)
    monkeypatch.setattr(book, "ran", set())
    monkeypatch.delenv("VPC_REAL_PC", raising=False)
    return tmp_path


def test_a_cell_is_written_only_for_a_named_column_and_leaves_the_list_of_what_never_ran(written, monkeypatch):
    book.note("term.new")
    assert not list(written.iterdir())
    monkeypatch.setenv("VPC_REAL_PC", "someone else")
    book.note("term.new")
    assert not list(written.iterdir())
    monkeypatch.setenv("VPC_REAL_PC", "mercy")
    book.note("term.close")
    book.note("setting.dnd", "fails", "why")
    told = json.loads((written / "results.json").read_text())["mercy"]
    assert told["term.close"] == {"result": "works", "why": ""} and told["setting.dnd"]["result"] == "fails"
    monkeypatch.setattr(book, "ran", set())                     # another run reads the file
    actions, rows = book.never_run()
    assert "term.close" not in actions.split(": ", 1)[1].split(", ")
    assert "term.history" in actions and "setting.dnd" in rows   # what failed has still not worked


def test_his_answers_are_written_with_the_reason_and_q_ends_the_list(written, monkeypatch):
    monkeypatch.setenv("VPC_REAL_PC", "girni")
    said = iter(["w", "nonsense", "f", "it stayed black", "n", "", "q"])
    with_him.ask_all(say=lambda line: None, ask=lambda prompt: next(said))
    told = json.loads((written / "with_him.json").read_text())["girni"]
    assert told["auth.pin.set"] == {"result": "works", "why": ""}
    assert told["term.new"] == told["term.attach"] == {"result": "fails", "why": "it stayed black"}
    assert told["term.root.new"] == {"result": "not here", "why": "no reason given"}
    assert "screen.open" not in told


def test_every_row_of_the_list_with_him_is_a_row_of_the_table():
    rows = table.rows()
    unknown = [row for _, _, shown in with_him.ITEMS for row in shown if row not in rows]
    assert not unknown


def test_without_a_column_the_list_with_him_asks_nothing(written, capsys):
    assert with_him.main([]) == 2
    assert "VPC_REAL_PC" in capsys.readouterr().out
    assert with_him.main(["--list"]) == 0


def test_a_change_is_put_back_whatever_happens_and_a_way_back_that_fails_is_named():
    back = []
    with pytest.raises(ZeroDivisionError), hands.put_back("the volume", lambda: back.append(1)):
        1 / 0
    assert back == [1]

    def broken():
        raise OSError("gone")
    with pytest.raises(AssertionError, match="the volume was NOT put back"), hands.put_back("the volume", broken):
        pass


@pytest.mark.parametrize("words, code, said", [([], 0, "does nothing"), (["reboot"], 2, "no such case"),
                                               (["proc_signal"], 2, "runs as root")])
def test_root_run_does_nothing_without_a_case_or_without_root(words, code, said):
    got = subprocess.run(["/usr/bin/python3", "-I", "-B", str(ROOT_RUN), *words], capture_output=True, text=True,
                         timeout=60)
    assert got.returncode == code and said in got.stdout, got.stderr
