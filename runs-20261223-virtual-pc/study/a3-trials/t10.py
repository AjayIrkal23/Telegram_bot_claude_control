"""10: the other way, a direct pty with our own 64 KB ring: what a replay loses, and what happens when its owner ends."""
import collections, os, pty, select, signal, sys, time, fcntl, termios, struct

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {"HOME": os.path.join(HERE, "home"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TERM": "xterm-256color", "PS1": "$ "}

def spawn():
    pid, fd = pty.fork()
    if pid == 0:
        os.execvpe("bash", ["bash", "--noprofile", "--norc"], ENV)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 90, 0, 0))
    return pid, fd

ring = collections.deque(); size = 0

def drain(fd, seconds, quiet=0.4):
    global size
    end, last = time.time() + seconds, time.time()
    while time.time() < end:
        if select.select([fd], [], [], 0.05)[0]:
            try:
                b = os.read(fd, 65536)
            except OSError:
                return
            ring.append(b); size += len(b); last = time.time()
            while size > 65536:
                size -= len(ring.popleft())
        elif time.time() - last > quiet:
            return

open(os.path.join(HERE, "big.txt"), "w").write("".join(f"row {i} " + "x" * 60 + "\n" for i in range(20000)))
pid, fd = spawn(); drain(fd, 1)
os.write(fd, f"vi -n -i NONE {HERE}/big.txt\r".encode()); drain(fd, 2)
entered = b"\x1b[?1049h" in b"".join(ring)
for _ in range(80):
    os.write(fd, b"\x06"); drain(fd, 0.3, quiet=0.05)          # page down
replay = b"".join(ring)
print(f"vi started: alternate-screen switch in the buffer {entered}; after 80 pages: still there {b'[?1049h' in replay}; "
      f"replay {len(replay)//1024} KB starts mid-sequence: {replay[:1] != b'\x1b'}")
os.write(fd, b"\x1b:q!\r"); drain(fd, 1); os.kill(pid, signal.SIGKILL); os.waitpid(pid, 0); os.close(fd)

# the owner of the pty ends (bot restart without tmux)
r, w = os.pipe()
owner = os.fork()
if owner == 0:
    p, f = spawn(); time.sleep(0.5); os.write(w, str(p).encode()); time.sleep(0.3); os._exit(0)
child = int(os.read(r, 20)); os.waitpid(owner, 0); time.sleep(0.8)
try:
    state = open(f"/proc/{child}/stat").read().rsplit(")", 1)[1].split()[0]
except OSError:
    state = "gone"
print("owner of a direct pty ends -> its shell:", state)
