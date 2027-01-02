"""The terminal bridge (contracts 13, 18): no byte lost or doubled, tmux's questions answered once, and no reading
on while the other side does not acknowledge."""
import asyncio
import hashlib
import subprocess
import sys
import time

from vpc.common.ptybridge import Viewer

ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TERM": "xterm-256color"}
QUERIES = b"\x1b[c\x1b[>c\x1b[>q\x1b]10;?\x1b\\\x1b]11;?\x07\x1b[?996n\x1b[14t\x1b[18t"
REPLIES = (b"\x1b[?1;2c" b"\x1b[>0;276;0c" b"\x1bP>|xterm.js\x1b\\" b"\x1b]10;rgb:d0d0/d0d0/d0d0\x1b\\"
           b"\x1b]11;rgb:0000/0000/0000\x1b\\")


class Seen:
    def __init__(self):
        self.frames: list[bytes] = []

    def __call__(self, data: bytes) -> None:
        self.frames.append(data)

    @property
    def data(self) -> bytes:
        return b"".join(self.frames)


def program(code: str) -> list[str]:
    return [sys.executable, "-c", "import os, select, sys, termios, time, tty, hashlib, signal\n" + code]


async def until(condition, seconds: float = 10) -> None:
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "it did not happen in time"
        await asyncio.sleep(0.01)


def scenario(code: str, then, cols=80, rows=24):
    async def run():
        seen = Seen()
        viewer = Viewer(program(code), ENV, cols, rows, seen)
        try:
            await then(viewer, seen)
        finally:
            viewer.close()
            await until(lambda: viewer.proc.poll() is not None)
        return viewer, seen

    return asyncio.run(run())


READ_ALL = """
def read_all(seconds):
    got = b""
    while select.select([0], [], [], seconds)[0]:
        got += os.read(0, 65536)
    return got
"""


def test_each_query_is_answered_once_and_never_shown():
    code = READ_ALL + f"""
os.write(1, b"a" + {QUERIES!r} + b"b"); time.sleep(0.1)
os.write(1, {QUERIES!r} + b"c"); time.sleep(0.1)
os.write(1, b"\\x1b[>"); time.sleep(0.05); os.write(1, b"0qd")        # cut between two reads
os.write(1, b"GOT " + read_all(0.5).hex().encode() + b" END")
"""

    async def then(viewer, seen):
        await until(lambda: b"END" in seen.data)

    _, seen = scenario(code, then)
    shown, got = seen.data.split(b"GOT ")
    assert shown == b"abcd"
    assert bytes.fromhex(got.split()[0].decode()) == REPLIES


def test_half_a_sequence_at_the_end_is_not_kept_back_for_ever():
    async def then(viewer, seen):
        await until(lambda: seen.data.endswith(b"\x1b["), 5)

    _, seen = scenario('os.write(1, b"abc\\x1b["); time.sleep(20)', then)
    assert seen.data == b"abc\x1b["


def test_an_endless_half_sequence_does_not_hold_the_stream_for_ever():
    # a sequence that never ends, longer than one frame: it was kept back whole and nothing was read any more
    code = ("data = b'\\x1b[' + b'1' * 70000 + b'END'\n"
            "while data: data = data[os.write(1, data):]\ntime.sleep(20)")

    async def then(viewer, seen):
        await until(lambda: seen.data.endswith(b"END"), 5)

    _, seen = scenario(code, then)
    assert seen.data == b"\x1b[" + b"1" * 70_000 + b"END"


def numbers(count: int) -> bytes:
    return b"".join(b"%09d\n" % n for n in range(count))


def test_it_stops_reading_at_128_kib_unacknowledged_and_loses_nothing():
    expected = numbers(100_000)                                   # 1 MB
    code = ("data = b''.join(b'%09d\\n' % n for n in range(100000))\n"
            "while data: data = data[os.write(1, data[:4096]):]\nos.write(1, b'END'); time.sleep(20)")

    async def then(viewer, seen):
        await until(lambda: len(seen.data) > 128 * 1024)
        await asyncio.sleep(0.3)
        stalled = len(seen.data)
        assert stalled <= (128 + 64) * 1024
        viewer.ack(stalled - 40 * 1024)                           # 40 KiB still open: not yet
        await asyncio.sleep(0.2)
        assert len(seen.data) == stalled
        viewer.ack(10**9)                                         # more than was sent counts as all of it
        await until(lambda: len(seen.data) > stalled)
        while not seen.data.endswith(b"END"):
            viewer.ack(len(seen.data))
            await asyncio.sleep(0.01)

    _, seen = scenario(code, then)
    assert hashlib.sha256(seen.data).digest() == hashlib.sha256(expected + b"END").digest()
    assert max(map(len, seen.frames)) <= 64 * 1024


def test_the_last_words_of_a_program_that_ends_arrive():
    code = "data = b'x' * 300000\nwhile data: data = data[os.write(1, data):]\nos.write(1, b'bye')"

    async def then(viewer, seen):
        while not viewer.closed.is_set():
            viewer.ack(len(seen.data))
            await asyncio.sleep(0.01)

    _, seen = scenario(code, then)
    assert seen.data == b"x" * 300000 + b"bye"


def test_what_is_typed_before_the_program_is_ready_is_not_lost():
    # as tmux does when it attaches: it flushes its terminal before its first output
    code = READ_ALL + """
time.sleep(0.3); termios.tcflush(0, termios.TCIOFLUSH); os.write(1, b"ready ")
os.write(1, b"GOT " + read_all(0.7) + b" END")
"""

    async def then(viewer, seen):
        viewer.write(b"early keys\r")
        await until(lambda: b"ready" in seen.data)
        viewer.write(b"later\x03\x04")
        await until(lambda: b"END" in seen.data)

    _, seen = scenario(code, then)
    assert seen.data == b"ready GOT early keys\rlater\x03\x04 END"    # nothing twice (no echo), nothing changed


def test_a_large_input_arrives_whole():
    data = numbers(6000)                                          # more than a pty takes at once
    code = f"""
os.write(1, b"go "); got = b""
while len(got) < {len(data)}:
    got += os.read(0, 999); time.sleep(0.001)
os.write(1, hashlib.sha256(got).hexdigest().encode() + b" END")
"""

    async def then(viewer, seen):
        viewer.write(data)
        await until(lambda: b"END" in seen.data, 20)

    _, seen = scenario(code, then)
    assert hashlib.sha256(data).hexdigest().encode() in seen.data


def test_the_size_reaches_the_program_and_is_clamped():
    code = """
def size(*_): os.write(1, b"[%d %d]" % tuple(os.get_terminal_size(1)))
signal.signal(signal.SIGWINCH, size); size(); time.sleep(20)
"""

    async def then(viewer, seen):
        await until(lambda: b"[100 30]" in seen.data)
        viewer.resize(9999, 1)
        await until(lambda: b"[500 5]" in seen.data)

    scenario(code, then, cols=100, rows=30)


def test_after_close_nothing_happens_and_the_program_is_gone():
    async def then(viewer, seen):
        await until(lambda: b"up" in seen.data)
        viewer.close()
        viewer.close()
        viewer.write(b"x")
        viewer.ack(5)
        viewer.resize(80, 24)
        assert viewer.closed.is_set()

    viewer, _ = scenario('signal.signal(signal.SIGHUP, signal.SIG_IGN); os.write(1, b"up"); time.sleep(60)', then)
    assert viewer.proc.returncode is not None                     # killed, since it ignored the hang-up


def wait_text(argv, env, seen_in_pane: str) -> str:
    end = time.monotonic() + 15
    while True:
        text = subprocess.run([*argv, "capture-pane", "-p", "-J", "-S", "-200", "-t", "=t:"], env=env,
                              capture_output=True, text=True, timeout=10).stdout
        if seen_in_pane in text:
            return text
        assert time.monotonic() < end, text[-500:]
        time.sleep(0.05)


def test_with_real_tmux_no_reply_is_typed_into_the_shell_and_a_flood_does_not_stop_the_program(tmux):
    argv, env = tmux
    subprocess.run([*argv, "new-session", "-d", "-s", "t", "-x", "80", "-y", "24", "/bin/sh"], env=env, check=True,
                   timeout=10)

    async def run():
        seen = Seen()
        viewer = Viewer([*argv, "attach", "-t", "=t"], env, 80, 24, seen)
        viewer.write(b"echo typed-$((40+2))\r")                   # at once, before tmux has drawn anything
        try:
            await until(lambda: b"typed-42" in seen.data)
            await asyncio.sleep(0.7)                              # tmux's questions and their answers
            viewer.write(b"yes flood | head -c 3000000; echo FINIS-$((1+1))\r")
            # nobody acknowledges: the program still ends, and what tmux holds is right
            await asyncio.to_thread(wait_text, argv, env, "FINIS-2")
            assert len(seen.data) <= 256 * 1024
            while b"FINIS-2" not in seen.data:
                viewer.ack(len(seen.data))
                await asyncio.sleep(0.02)
        finally:
            viewer.close()
        return seen

    seen = asyncio.run(run())
    pane = wait_text(argv, env, "FINIS-2")
    assert "?1;2c" not in pane and "rgb:" not in pane and "xterm.js" not in pane
    assert not any(q in seen.data for q in (b"\x1b[c", b"\x1b[>c", b"\x1b[>q", b"\x1b]10;?", b"\x1b]11;?"))
    attached = subprocess.run([*argv, "list-sessions"], env=env, capture_output=True, text=True, timeout=10).stdout
    assert attached.startswith("t:")                              # closing a viewer only detaches
