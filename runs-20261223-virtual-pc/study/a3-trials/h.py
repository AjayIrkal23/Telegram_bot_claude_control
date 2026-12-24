"""Scratch harness: a tmux server on a private socket, clients attached in ptys (what the bridge would do)."""
import fcntl, os, pty, select, shlex, struct, subprocess, sys, termios, time

HERE = os.path.dirname(os.path.abspath(__file__))
TMUX = os.environ.get("TMUX_BIN", "/usr/bin/tmux")
SOCK = os.path.join(HERE, "s" + os.path.basename(os.path.dirname(TMUX))[:3] + ".sock")
CONF = os.path.join(HERE, "term.tmux.conf")
HOME = os.path.join(HERE, "home")          # scratch HOME: vim, htop and bash write there, not into the real one
os.makedirs(HOME, exist_ok=True)
CLEAN = {"HOME": HOME, "PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"}
PANE = ["env", "-i", f"HOME={HOME}", "PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LANG=C.UTF-8", "TERM=tmux-256color",
        "COLORTERM=truecolor", "HISTFILE=/dev/null", "PS1=$ ", "bash", "--noprofile", "--norc"]


def t(*args, env=None):
    p = subprocess.run([TMUX, "-u", "-S", SOCK, "-f", CONF, *args], env=env or CLEAN, capture_output=True, timeout=60)
    return p.stdout.decode(errors="replace").rstrip("\n") if p.returncode == 0 else f"ERR {p.returncode}: {p.stderr.decode().strip()}"


RACES = []


def new(name, cmd=None, cwd=HERE, x=80, y=24):
    for _ in range(40):          # right after kill-server the old server may still be going away
        out = t("new-session", "-d", "-s", name, "-c", cwd, "-x", str(x), "-y", str(y), shlex.join(cmd or PANE))
        if not out.startswith("ERR"):
            return out
        RACES.append(out)
        time.sleep(0.05)
    raise RuntimeError(out)


def winsize(fd, x, y):
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", y, x, 0, 0))


class Client:
    """`tmux attach` in its own pty; setsid --ctty gives it the controlling terminal (so resizing sends SIGWINCH)."""
    def __init__(self, name, x=80, y=24, term="xterm-256color", env=None, flags=("-u",), extra=()):
        self.fd, slave = pty.openpty()
        winsize(self.fd, x, y)
        base = {"HOME": HOME, "PATH": "/usr/bin:/bin", "TERM": term} if env is None else env
        self.p = subprocess.Popen(["setsid", "--ctty", TMUX, *flags, "-S", SOCK, "-f", CONF, *extra, "attach", "-t", f"={name}"],
                                  stdin=slave, stdout=slave, stderr=slave, env=base, close_fds=True)
        os.close(slave)

    def read(self, seconds=1.0, quiet=0.3, rate=None):
        """All bytes until `quiet` s of silence or `seconds`; rate = max bytes per second (a slow phone)."""
        out, end, last = b"", time.time() + seconds, time.time()
        while time.time() < end:
            if select.select([self.fd], [], [], 0.05)[0]:
                try:
                    chunk = os.read(self.fd, 4096 if rate else 65536)
                except OSError:
                    break
                if not chunk:
                    break
                out, last = out + chunk, time.time()
                if rate:
                    time.sleep(len(chunk) / rate)
            elif time.time() - last > quiet:
                break
        return out

    def send(self, data):
        os.write(self.fd, data if isinstance(data, bytes) else data.encode())

    def resize(self, x, y):
        winsize(self.fd, x, y)

    def close(self):
        self.p.kill(); self.p.wait(); os.close(self.fd)


def keys(name, *k):
    return t("send-keys", "-t", f"={name}:", *k)


def screen(name, *extra):
    return t("capture-pane", "-p", "-t", f"={name}:", *extra)


def fmt(name, f):
    return t("display-message", "-p", "-t", f"={name}:", f)


def done():
    t("kill-server")
    for p in (SOCK,):
        if os.path.exists(p):
            os.unlink(p)
