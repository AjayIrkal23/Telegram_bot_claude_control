"""What the tests of the system area stand on: a `ctx` that runs nothing, a clock, an NVIDIA library, and trees that
look like /proc and /sys. A command that no test named fails the test, so that nothing real runs by accident."""
import os
import types
from pathlib import Path


class Clock:
    """Stands still until a test moves it; `sleep` moves it."""

    def __init__(self):
        self.now, self.slept = 1000.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def fake_nvml(cards):
    """The calls of libnvidia-ml that are used, with their pointers. A card without `fan` has no fan sensor."""
    def put(pointer, value):
        pointer._obj.value = value
        return 0

    def card(handle):
        return cards[handle.value - 1]

    def name(handle, buffer, length):
        buffer.value = card(handle)["name"].encode()
        return 0

    def utilization(handle, pointer):
        pointer._obj.gpu = card(handle)["util"]
        return 0

    def memory(handle, pointer):
        pointer._obj.total, pointer._obj.used = card(handle)["mem"]
        return 0

    def procs(kind):
        def run(handle, count, infos):
            found = card(handle).get(kind, [])
            room, count._obj.value = count._obj.value, len(found)
            if len(found) > room:
                return 7                        # NVML_ERROR_INSUFFICIENT_SIZE: nothing is written
            for i, (pid, used) in enumerate(found):
                infos[i].pid, infos[i].used = pid, used
            return 0
        return run

    return types.SimpleNamespace(
        nvmlInit_v2=lambda: 0, nvmlDeviceGetCount_v2=lambda p: put(p, len(cards)),
        nvmlDeviceGetHandleByIndex_v2=lambda index, p: put(p, index + 1), nvmlDeviceGetName=name,
        nvmlDeviceGetUtilizationRates=utilization, nvmlDeviceGetMemoryInfo=memory,
        nvmlDeviceGetTemperature=lambda h, sensor, p: put(p, card(h)["temp"]),
        nvmlDeviceGetPowerUsage=lambda h, p: put(p, card(h)["mw"]),
        nvmlDeviceGetFanSpeed=lambda h, p: 3 if card(h).get("fan") is None else put(p, card(h)["fan"]),
        nvmlDeviceGetComputeRunningProcesses_v3=procs("compute"),
        nvmlDeviceGetGraphicsRunningProcesses_v3=procs("graphics"))


class FakeCtx:
    """runs: [(beginning of the argv, out) or (beginning, rc, out, err)]. The longest beginning that fits is taken."""

    def __init__(self, pc="mercy", unlocked=True, config=None, runs=(), env=None, reads=None, switches=None):
        self.pc, self.unlocked, self.config = pc, unlocked, {"wake": {}} | (config or {})
        self.ran: list[list[str]] = []
        self.envs: list[dict | None] = []
        self.runs = list(runs)
        self._env = env or {"XDG_RUNTIME_DIR": "/run/user/1000", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/x/bus",
                            "PATH": "/usr/bin"}
        self.switches = switches or {}
        self.root = _Root(reads or {})
        self.sid = self.device = None

    async def run(self, argv, stdin=None, timeout=20, env=None):
        self.ran.append(list(argv))
        self.envs.append(env)
        for beginning, *answer in sorted(self.runs, key=lambda row: -len(row[0])):
            if argv[:len(beginning)] == list(beginning):
                if len(answer) == 1:
                    return 0, answer[0], ""
                return tuple(answer)
        raise AssertionError(f"this command was not expected: {argv}")

    async def env(self):
        return dict(self._env)

    def commands(self, *beginning) -> list[list[str]]:
        return [argv for argv in self.ran if argv[:len(beginning)] == list(beginning)]


class _Root:
    def __init__(self, reads):
        self.reads, self.asked = reads, []

    async def read(self, what):
        self.asked.append(what)
        value = self.reads[what]
        if isinstance(value, Exception):
            raise value
        return value


def tree(root: Path, files: dict[str, str | bytes]) -> Path:
    """Writes each file under `root`; a name that ends in / is an empty folder."""
    for name, content in files.items():
        path = root / name
        if name.endswith("/"):
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content)
    return root


def stat_line(pid: int, comm: str, ppid=1, ticks=0, nice=0, start=100, rss=10) -> str:
    """/proc/<pid>/stat: the name may hold blanks and brackets, the fields stand behind its last bracket."""
    after = ["S", str(ppid), "0", "0", "0", "0", "0", "0", "0", "0", "0", str(ticks), "0", "0", "0", "0", str(nice),
             "1", "0", str(start), "0", str(rss)]
    return f"{pid} ({comm}) {' '.join(after)} 0 0\n"


def process(proc: Path, pid: int, comm: str, argv=None, cgroup="/user.slice/user-1000.slice/session-2.scope",
            uid: int | None = None, exe: str = "", **stat) -> None:
    folder = proc / str(pid)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "stat").write_text(stat_line(pid, comm, **stat))
    (folder / "cmdline").write_bytes(b"".join(a.encode() + b"\0" for a in ([comm] if argv is None else argv)))
    (folder / "cgroup").write_text(f"0::{cgroup}\n")
    if exe and not (folder / "exe").is_symlink():
        os.symlink(exe, folder / "exe")
