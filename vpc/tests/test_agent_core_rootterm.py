"""Root terminals: the agent only carries the frames between the browser and vpc-root."""
import asyncio
import json

from test_agent_core_fakeroot import frame
from test_agent_core_sockets import ended
from test_agent_core_world import eventually, in_world

from vpc.agent.context import VpcError


class Shell:
    """vpc-root's end of term_attach."""

    def __init__(self):
        self.frames, self.writer, self.ended = [], None, False

    async def serve(self, message, reader, writer):
        self.writer = writer
        try:
            while True:
                head = await reader.readexactly(5)
                payload = await reader.readexactly(int.from_bytes(head[1:], "big"))
                self.frames.append((head[0], payload))
                if head[0] == 0:
                    writer.write(frame(0, payload.upper()))
                if payload == b"exit\r":
                    writer.write(frame(1, b'{"t":"exit","status":0}'))
                    return
        except asyncio.IncompleteReadError:
            pass
        finally:
            self.ended = True


@in_world()
async def test_a_root_terminal_goes_through(w):
    shell = Shell()
    w.root.streams["term_attach"] = shell.serve
    w.root.answers["term_attach"] = {"id": "r1", "title": "journalctl"}
    w.root.acts["term.root.attach"] = {"result": {"attach": "A1"}}
    b = await w.browser(unlocked=True)
    answer = (await b.signed("term.root.attach", id="r1", cols=100, rows=30))["data"]
    assert set(answer) == {"ticket"}
    ws = await w.socket("/ws/term")
    await ws.send_str(json.dumps(answer))
    assert json.loads((await ws.receive()).data) == {"t": "ok", "id": "r1", "title": "journalctl", "root": True}
    call, = w.root.of("term_attach")
    assert (call["sid"], call["attach"], call["cols"], call["rows"]) == (b.ready["sid"], "A1", 100, 30)
    await ws.send_bytes(b"\xffls\r")
    assert (await ws.receive()).data == b"\xffLS\r"
    await ws.send_str('{"t":"resize","cols":80,"rows":24}')
    await eventually(lambda: len(shell.frames) == 2)
    assert shell.frames == [(0, b"\xffls\r"), (1, b'{"t":"resize","cols":80,"rows":24}')]
    big = bytes(range(256)) * 1000
    shell.writer.write(frame(0, big) * 4)
    assert b"".join([(await ws.receive()).data for _ in range(4)]) == big * 4
    for on, seen in (("true", {"r1"}), ("false", set()), ("true", {"r1"})):
        await ws.send_str('{"t":"seen","on":%s}' % on)
        await eventually(lambda: w.app.sockets.seen() == seen)
    await ws.send_bytes(b"exit\r")
    assert (await ws.receive()).data == b"EXIT\r"
    assert json.loads((await ws.receive()).data) == {"t": "exit", "status": 0}
    assert await ended(ws) == 1000
    await eventually(lambda: w.app.sockets.seen() == set())
    # one that the browser leaves is let go at vpc-root, and so is one whose unlock ends
    for leave in (lambda ws: ws._conn.transport.abort(), lambda ws: w.root.event("lock_all")):
        shell.ended = False
        ws = await w.socket("/ws/term")
        await ws.send_str(json.dumps((await b.signed("term.root.attach", id="r1", cols=100, rows=30))["data"]))
        await ws.receive()
        leave(ws)
        await eventually(lambda: shell.ended)


@in_world()
async def test_a_root_terminal_that_is_refused(w):
    w.root.answers["term_attach"] = VpcError("not_found", "This terminal has ended.")
    w.root.acts["term.root.attach"] = {"result": {"attach": "A1"}}
    b = await w.browser(unlocked=True)
    ws = await w.socket("/ws/term")
    await ws.send_str(json.dumps((await b.signed("term.root.attach", id="r1", cols=100, rows=30))["data"]))
    error = json.loads((await ws.receive()).data)
    assert error == {"t": "error", "code": "not_found", "msg": "This terminal has ended."}
    await ended(ws)
