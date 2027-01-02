"""One viewer of one terminal: `tmux attach` in a pty of its own, for the agent's terminals and vpc-root's.

Output is gathered for 10 ms and handed on as bytes, never decoded (a read may end inside a character). Above
128 KiB that the app has not acknowledged nothing is read, until less than 32 KiB are open; tmux then drops what it
cannot send and draws the screen again. tmux's questions to the terminal are answered here, each once, and never
passed on: a late or second answer would be typed into the shell."""
import asyncio
import fcntl
import os
import pty
import re
import struct
import subprocess
import termios
import tty

HIGH, LOW = 128 * 1024, 32 * 1024
FRAME = 64 * 1024
GATHER = 0.01
HOLD = 0.2                      # so long half a sequence waits for its rest
INPUT_MAX = 4 * 1024 * 1024
QUERY = re.compile(rb"\x1b\[(?:0?c|>0?c|>0?q|\?996n|1[48]t)|\x1b\]1[01];\?(?:\x1b\\|\x07)")
PARTIAL = re.compile(rb"\x1b(?:\[[>?]?[0-9]{0,3}|\](?:1[01]?;?\??\x1b?)?)?\Z")     # no longer than a question
REPLIES = {b"\x1b[c": b"\x1b[?1;2c", b"\x1b[>c": b"\x1b[>0;276;0c", b"\x1b[>q": b"\x1bP>|xterm.js\x1b\\",
           b"\x1b]10;?": b"\x1b]10;rgb:d0d0/d0d0/d0d0\x1b\\", b"\x1b]11;?": b"\x1b]11;rgb:0000/0000/0000\x1b\\"}


class Viewer:
    """Made inside a running event loop. send(bytes) gets the output; `closed` is set when the viewer has ended,
    by close() or because the program did."""

    def __init__(self, argv: list[str], env: dict, cols: int, rows: int, send):
        self.loop, self.send, self.closed = asyncio.get_running_loop(), send, asyncio.Event()
        self._sent = self._acked = 0
        self._tail, self._input, self._answered = b"", bytearray(), set()
        self._ready = self._paused = False
        self._gather = self._held = None
        self._fd, slave = pty.openpty()
        try:
            tty.setraw(slave)           # no echo and no line editing of what comes before the program is up
            self.resize(cols, rows)
            # setsid --ctty: the controlling terminal (so a resize reaches tmux) without forking a threaded process
            self.proc = subprocess.Popen(["/usr/bin/setsid", "--ctty", *argv], stdin=slave, stdout=slave,
                                         stderr=slave, env=env)
        except BaseException:
            os.close(self._fd)
            raise
        finally:
            os.close(slave)
        os.set_blocking(self._fd, False)
        self.loop.add_reader(self._fd, self._wake)
        # tmux flushes its terminal as it takes it over, before its first output: input waits for that
        self._start = self.loop.call_later(2, self._go)

    def _wake(self) -> None:
        self.loop.remove_reader(self._fd)
        if self._held:                  # the rest of a half sequence may be what has just come
            self._held.cancel()
        self._gather = self.loop.call_later(GATHER, self._drain)

    def _go(self) -> None:
        if not self._ready and self._fd is not None:
            self._ready = True
            self._flush()

    def _drain(self) -> None:
        if self._fd is None:
            return
        data, ended = bytearray(self._tail), False
        self._tail = b""
        try:
            while len(data) < FRAME:
                if not (chunk := os.read(self._fd, FRAME - len(data))):
                    ended = True
                    break
                data += chunk
        except BlockingIOError:
            pass
        except OSError:                 # the program is gone; what was read before still counts
            ended = True
        if data:
            self._go()
        for query in QUERY.findall(data):
            key = re.sub(rb"\x1b\\$|\x07$|0(?=[cq]$)", b"", query)
            if key in REPLIES and key not in self._answered:
                self._answered.add(key)
                self.write(REPLIES[key])
        out = QUERY.sub(b"", bytes(data))
        if not ended and (cut := PARTIAL.search(out)):
            out, self._tail = out[:cut.start()], out[cut.start():]
        self._emit(out)
        if ended:
            self.close()
        elif self._fd is not None:
            if self._tail:
                self._held = self.loop.call_later(HOLD, self._release)
            if self._sent - self._acked > HIGH:
                self._paused = True
            else:
                self.loop.add_reader(self._fd, self._wake)

    def _release(self) -> None:
        data, self._tail = self._tail, b""
        self._emit(data)

    def _emit(self, data: bytes) -> None:
        if data:
            self._sent += len(data)
            try:
                self.send(data)
            except Exception:
                self.close()            # end visibly rather than go on with a hole in the stream
                raise

    def ack(self, total: int) -> None:
        """total: how many bytes the app has drawn since the viewer began."""
        self._acked = max(self._acked, min(total, self._sent))
        if self._paused and self._sent - self._acked < LOW and self._fd is not None:
            self._paused = False
            self.loop.add_reader(self._fd, self._wake)

    def write(self, data: bytes) -> None:
        if self._fd is None or not data:
            return
        if len(self._input) + len(data) > INPUT_MAX:
            self.close()                # nothing reads it: never drop bytes from the middle
            return
        self._input += data
        if self._ready:
            self._flush()

    def _flush(self) -> None:
        if self._input:
            try:
                del self._input[:os.write(self._fd, self._input)]
            except BlockingIOError:
                pass
            except OSError:
                self.close()
                return
        if self._input:
            self.loop.add_writer(self._fd, self._flush)
        else:
            self.loop.remove_writer(self._fd)

    def resize(self, cols: int, rows: int) -> None:
        if self._fd is not None:
            size = struct.pack("HHHH", min(max(rows, 5), 300), min(max(cols, 10), 500), 0, 0)
            fcntl.ioctl(self._fd, termios.TIOCSWINSZ, size)

    def close(self) -> None:
        """Only this viewer: tmux's client gets a hang-up, the terminal goes on."""
        if self._fd is None:
            return
        for timer in (self._gather, self._held, self._start):
            if timer:
                timer.cancel()
        self.loop.remove_reader(self._fd)
        self.loop.remove_writer(self._fd)
        os.close(self._fd)
        self._fd = None
        self.closed.set()
        self.loop.run_in_executor(None, self._reap)

    def _reap(self) -> None:
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
