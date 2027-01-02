"""The thread that takes the pictures of an X server, with a server of the test's own: what fails now and then, what
cannot be had, and what nobody foresaw. It needs `gi`, so it runs under /usr/bin/python3."""
import json
import subprocess
from pathlib import Path

import pytest
from test_screen_world import PYTHON, needs

pytestmark = needs(PYTHON)
FAKES = """
import ctypes as c, itertools, json, sys
from types import SimpleNamespace as S
sys.path.insert(0, sys.argv[1])
from vpc.screen import grab
grab.Gst.init(None)
grab.soon = lambda call, *args: call(*args)
grab.X = S(XDefaultRootWindow=lambda d: 1, XDefaultScreen=lambda d: 0, XDefaultVisual=lambda d, s: 0,
           XDefaultDepth=lambda d, s: 24, XCloseDisplay=lambda d: None, XSync=lambda d, n: None, XFree=lambda p: None)
said = {}
"""


def run(script: str) -> dict:
    root = str(Path(__file__).resolve().parents[2])
    done = subprocess.run([PYTHON, "-I", "-c", FAKES + script + "\nprint(json.dumps(said))", root], capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout.splitlines()[-1])


def test_pictures_that_fail_now_and_then_are_no_new_monitor():
    """Only failures one after the other say that the monitor has changed; a still screen sends no picture to count."""
    said = run("""
answers = iter([1] + [0, 1] * 8 + [0, 0, 0])
asked, pictures = [], []
grab.EXT = S(XShmGetImage=lambda *a: asked.append(1) or next(answers))
grab.libc = S(memcmp=lambda *a: 0)
memory = S(at=c.create_string_buffer(16), image=None, length=16)
grabber = grab.Grabber({"x": 0, "y": 0, "w": 2, "h": 2}, 30, pictures.append, None)
grabber._turn = 0.001
try:
    grabber._look(None, memory, memory)
except OSError as error:
    said = {"why": str(error), "asked": len(asked), "pictures": len(pictures)}
""")
    assert said == {"why": "the monitor has changed", "asked": 20, "pictures": 1}


@pytest.mark.parametrize("attached,freed", [(False, [5]), (True, [5])])
def test_shared_memory_never_stays_behind(attached, freed):
    """A segment that nobody removes lives until the PC is started again, long after this process."""
    said = run(f"""
removed = []
class Image(c.Structure):
    _fields_ = [("bits_per_pixel", c.c_int), ("red_mask", c.c_ulong), ("bytes_per_line", c.c_int), ("data", c.c_void_p)]
memory = c.create_string_buffer(64)
made = c.pointer(Image(32, 0xFF0000, 8, None))
grab.EXT = S(XShmCreateImage=lambda *a: made, XShmAttach=lambda *a: 1, XShmDetach=lambda *a: 1)
grab.libc = S(shmget=lambda *a: 5, shmdt=lambda at: 0, shmctl=lambda number, *a: removed.append(number),
              shmat=lambda *a: c.addressof(memory) if {attached} else c.c_void_p(-1).value)
try:
    grab._Memory(None, (2, 2)).close()
except OSError:
    pass
said = {{"freed": removed}}
""")
    assert said == {"freed": freed}


def test_an_error_nobody_foresaw_still_reaches_the_main_loop():
    """A thread that just dies leaves the picture standing for ever, with nothing to say why."""
    said = run("""
def gone():
    raise MemoryError("no room")
grab.connect = gone
grabber = grab.Grabber({"x": 0, "y": 0, "w": 2, "h": 2}, 30, None, lambda why: said.update(why=why))
grabber.run()
""")
    assert said == {"why": "no room"}
