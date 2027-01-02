"""Commands of vpc-root: an argument list, a program of the system, an environment made from nothing, an end in time.
In test mode with exec: "record" (contracts 2) they are written down and answered from a file instead."""
import base64
import json
import os
import signal
import stat
import subprocess
import tempfile

from vpc.common.protocol import VpcError

FOLDERS = ("/usr/bin", "/usr/sbin")
ENV = {"PATH": "/usr/sbin:/usr/bin", "HOME": "/root", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}


def program(name: str) -> str:
    """The full path of a program of the system. Nothing from /usr/local, a home folder or the present folder."""
    path = name if "/" in name else next((f"{f}/{name}" for f in FOLDERS if os.path.isfile(f"{f}/{name}")), "")
    if os.path.dirname(path) not in FOLDERS or not os.path.isfile(path) or not os.access(path, os.X_OK):
        raise VpcError("not_supported", f"{os.path.basename(name)} is not installed on this PC.")
    return path


class Runner:
    def __init__(self, config):
        self.record, self._fixtures = config.record, config.fixtures
        self._log = config.state_dir / "exec.log"

    def __call__(self, argv: list[str], input: str | bytes | None = None, timeout: float = 60,
                 env: dict | None = None, started=lambda child: None) -> tuple[int, str, str]:
        """(rc, out, err). Blocks: vpc-root calls it in a thread. What goes to `input` is never written down.
        started(child) lets the caller end it early with stop()."""
        if not argv or not all(isinstance(a, str) and "\0" not in a for a in argv):
            raise VpcError("bad_args", "That is no command.")
        if self.record:
            return self.recorded(argv, input is not None)
        data = input.encode() if isinstance(input, str) else input
        path = program(argv[0])
        try:
            child = subprocess.Popen([path, *argv[1:]], env={**ENV, **(env or {})}, cwd="/",
                                     stdin=subprocess.DEVNULL if data is None else subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        except OSError as error:                # no memory, too many files, an argument that is too long
            raise VpcError("failed", f"{os.path.basename(path)}: {error.strerror}") from None
        started(child)
        try:
            out, err = child.communicate(data, timeout)
        except subprocess.TimeoutExpired:
            raise VpcError("timeout", f"{os.path.basename(argv[0])} took too long.") from None
        finally:
            if child.poll() is None:
                self.stop(child)
                child.wait()
                for pipe in (child.stdin, child.stdout, child.stderr):
                    if pipe:
                        pipe.close()
        return child.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")

    @staticmethod
    def stop(child: subprocess.Popen) -> None:
        """Ends it and what it started."""
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def recorded(self, argv: list[str], stdin: bool = False) -> tuple[int, str, str]:
        self._note({"argv": argv, **({"stdin": True} if stdin else {})})
        try:
            answers = json.loads((self._fixtures / "exec.json").read_text()) if self._fixtures else []
        except OSError:
            answers = []
        for answer in answers:
            if argv[:len(answer["argv"])] == answer["argv"]:
                return answer.get("rc", 0), answer.get("out", ""), answer.get("err", "")
        return 0, "", ""

    def _note(self, line: dict) -> None:
        with open(self._log, "a") as file:
            file.write(json.dumps(line) + "\n")

    def restore(self, path: str, b64: str, mode: int) -> None:
        """Puts a file back as it was, whole or not at all."""
        if self.record:
            self._note({"restore": path})
            return
        data = base64.b64decode(b64)
        if _holds(path, data, mode):            # on a full disk, writing it anew would say that it is not back
            return
        # a name of its own: undo.py is another process and may put the same file back at the same time
        fd, beside = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".vpc-", suffix=".vpc-back")
        try:
            with open(fd, "wb") as file:
                file.write(data)
                os.fchmod(fd, mode)
                file.flush()
                os.fsync(fd)
            os.replace(beside, path)
        except BaseException:
            os.unlink(beside)
            raise


def _holds(path: str, data: bytes, mode: int) -> bool:
    """Whether the file is, as ours and with these rights, what would be written."""
    try:
        with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
            found = os.fstat(file.fileno())
            return (stat.S_ISREG(found.st_mode) and found.st_uid == os.geteuid() and stat.S_IMODE(found.st_mode) == mode
                    and found.st_size == len(data) and file.read() == data)
    except OSError:
        return False
