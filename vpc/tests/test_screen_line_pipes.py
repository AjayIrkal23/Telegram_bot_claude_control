"""Calls that keep their order (`line.py`), and the pipes of the clipboard (`pipes.py`)."""
import os
import threading

import pytest

from vpc.screen import pipes
from vpc.screen.line import Line


class Later:
    def __init__(self):
        self.calls, self.done = [], []
        self.line = Line(lambda seconds, call: self.calls.append(call))

    def does(self, name):
        return lambda: self.done.append(name)

    def fails(self):
        self.done.append("fails")
        raise RuntimeError("no clipboard here")

    def pass_on(self):
        self.calls.pop(0)()


def test_what_comes_after_a_wait_waits_too_and_keeps_its_order():
    w = Later()
    w.line.do(w.does("a"))
    w.line.wait(1)
    w.line.do(w.does("b"))
    w.line.wait(1)
    w.line.do(w.does("c"))
    assert w.done == ["a"]
    w.pass_on()
    assert w.done == ["a", "b"]
    w.line.do(w.does("d"))
    w.pass_on()
    assert w.done == ["a", "b", "c", "d"] and not w.calls


@pytest.mark.parametrize("how", ["its turn", "flush"])
def test_a_call_that_fails_takes_nothing_with_it(how, capsys):
    """Behind it may be the release of a key, which would stay down for ever on an X server."""
    w = Later()
    w.line.wait(1)
    w.line.do(w.fails)
    w.line.do(w.does("release"))
    w.line.wait(1)
    w.line.do(w.does("more"))
    if how == "flush":
        w.line.flush()
        w.pass_on()                                 # a timer of before: nothing happens twice
    else:
        w.pass_on()
        w.pass_on()
    assert w.done == ["fails", "release", "more"]
    assert "no clipboard here" in capsys.readouterr().err       # and the journal says it


def test_a_program_that_promises_text_and_never_sends_it():
    read, write = os.pipe()
    assert pipes.read_all(read, 100, 0.05) is None
    os.write(write, b"half")
    assert pipes.read_all(read, 100, 0.05) is None
    os.write(write, b"x" * 200)
    assert pipes.read_all(read, 100, 0.05) == b"x" * 100
    os.close(write)
    os.close(read)


def test_a_program_that_stops_reading():
    """Also when the pipe still has some room, but not for the whole next part: a plain write would wait for ever."""
    read, write = os.pipe()
    os.write(write, b"x" * 1000)
    said = []
    writer = threading.Thread(target=lambda: said.append(pipes.write_all(write, b"x" * 1_000_000, 0.05)), daemon=True)
    writer.start()
    writer.join(5)
    assert said == [False]
    os.close(read)
    os.close(write)


def test_a_long_text_goes_through_whole():
    read, write = os.pipe()
    text, got = os.urandom(1_000_000), []
    reader = threading.Thread(target=lambda: got.append(pipes.read_all(read, 2_000_000, 5)))
    reader.start()
    assert pipes.write_all(write, text, 5) is True
    os.close(write)
    reader.join(10)
    os.close(read)
    assert got == [text]
