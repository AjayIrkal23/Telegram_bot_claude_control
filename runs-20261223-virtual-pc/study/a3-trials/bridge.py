"""The recommended core of the PC-side bridge: one viewer of one terminal = one `tmux attach` in its own pty."""
import asyncio, fcntl, os, pty, re, struct, subprocess, termios

HIGH, LOW = 64 * 1024, 16 * 1024           # bytes sent to the viewer and not yet acknowledged
GATHER = 0.01                              # seconds output is gathered before it is sent
# tmux's questions to the terminal: answered here, once, and never passed on (a late or second reply is typed into the shell)
QUERY = re.compile(rb"\x1b\[(?:>?c|>q|\?996n|1[48]t)|\x1b\]1[01];\?(?:\x1b\\|\x07)")
REPLY = {b"\x1b[c": b"\x1b[?1;2c", b"\x1b[>c": b"\x1b[>0;276;0c", b"\x1b[>q": b"\x1bP>|xterm.js\x1b\\",
         b"\x1b]10;?\x1b\\": b"\x1b]10;rgb:d0d0/d0d0/d0d0\x1b\\", b"\x1b]11;?\x1b\\": b"\x1b]11;rgb:0000/0000/0000\x1b\\"}
PARTIAL = re.compile(rb"\x1b(?:\[[>?]?[0-9]*|\](?:1[01]?;?\??\x1b?)?)?$")   # an unfinished query at the end of a read


class Viewer:
    def __init__(self, argv: list[str], env: dict, cols: int, rows: int, send):
        self.send, self.unacked, self.tail, self.out, self.paused = send, 0, b"", bytearray(), False
        self.loop = asyncio.get_running_loop()
        self.fd, slave = pty.openpty()
        self.resize(cols, rows)
        # setsid --ctty: controlling terminal (so that a resize reaches tmux) without forking inside a threaded process
        self.proc = subprocess.Popen(["setsid", "--ctty", *argv], stdin=slave, stdout=slave, stderr=slave, env=env)
        os.close(slave)
        os.set_blocking(self.fd, False)
        self.loop.add_reader(self.fd, self._read)

    def _read(self):
        # output comes in pieces of a few bytes: wait a moment and send what has gathered as one message
        self.loop.remove_reader(self.fd)
        self.loop.call_later(GATHER, self._drain)

    def _drain(self):
        if self.fd is None:
            return
        data = bytearray(self.tail)
        try:
            while len(data) < 65536 and (chunk := os.read(self.fd, 65536)):
                data += chunk
        except BlockingIOError:
            pass
        except OSError:                     # the client has ended: detached, session gone
            return self.close()
        for query in QUERY.findall(data):
            self.write(REPLY.get(query.replace(b"\x07", b"\x1b\\"), b""))
        data = QUERY.sub(b"", bytes(data))
        cut = PARTIAL.search(data)
        data, self.tail = (data[:cut.start()], data[cut.start():]) if cut else (data, b"")
        if data:
            self.unacked += len(data)
            self.send(data)                 # bytes, never decoded here: a read may end inside a UTF-8 character
        if self.unacked > HIGH:
            self.paused = True              # not read again until acknowledged: tmux drops the rest and redraws later
        else:
            self.loop.add_reader(self.fd, self._read)

    def ack(self, n: int):
        self.unacked = max(0, self.unacked - n)
        if self.paused and self.unacked < LOW and self.fd is not None:
            self.paused = False
            self.loop.add_reader(self.fd, self._read)

    def write(self, data: bytes):
        if data and self.fd is not None:
            self.out += data
            self._flush()

    def _flush(self):
        try:
            del self.out[:os.write(self.fd, self.out)]
        except BlockingIOError:
            pass
        except OSError:
            return self.close()
        if self.out:
            self.loop.add_writer(self.fd, self._flush)
        else:
            self.loop.remove_writer(self.fd)

    def resize(self, cols: int, rows: int):
        if self.fd is not None:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", min(max(rows, 5), 300), min(max(cols, 10), 500), 0, 0))

    def close(self):
        if self.fd is None:
            return
        self.loop.remove_reader(self.fd)
        self.loop.remove_writer(self.fd)
        os.close(self.fd)                   # hangs up the tmux client; the terminal itself goes on
        self.fd = None
        self.loop.run_in_executor(None, self.proc.wait)
