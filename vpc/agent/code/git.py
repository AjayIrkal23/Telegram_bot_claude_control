"""git, only to look (contracts 23.3). A folder that somebody sent him must not run a program because he opens it, and his look
must not take the lock of the index from Claude, who commits in the same moment."""
import os
import re
import signal
import subprocess
from contextlib import suppress

from ...common.protocol import VpcError

TIMEOUT = 10
PROGRAM = "git"
# "unsafe repository": the older words, git 2.34 on girni
_NOT_YOURS = re.compile(rb"dubious ownership|unsafe repository")
_OWN = ("system", "global")             # scopes that are the user's; everything else came with the folder
LATER = 2                               # s after the limit of a call
# git, and beside it in its group one that ends the whole group after $1 seconds, should the agent not be there any more to do
# it. A fixed text: what comes from outside stays an argument. Not `timeout`: that of Ubuntu 26.04 leaves git's children alone.
_WATCHED = '(sleep "$1"; kill -KILL 0) > /dev/null 2>&1 < /dev/null & shift; exec "$@"'


def environment(root: str) -> dict:
    home = os.path.expanduser("~")
    env = {
        "HOME": home, "PATH": f"/usr/local/bin:/usr/bin:/bin:{home}/.local/bin", "LC_ALL": "C.UTF-8",
        "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0",
        # A repository with parts left out would fetch them, over ssh or a helper that it names itself.
        "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none",
        "GIT_CEILING_DIRECTORIES": os.path.dirname(os.path.realpath(root)),     # a broken .git does not mean the one above
        "VPC_NONE": "", "VPC_FALSE": "false",
    }
    if "XDG_CONFIG_HOME" in os.environ:
        env["XDG_CONFIG_HOME"] = os.environ["XDG_CONFIG_HOME"]
    return env


def _call(root: str, options: list[str], args: list[str], timeout: float) -> tuple[int, bytes]:
    argv = [PROGRAM, "-C", root, "--no-pager", "-c", "core.fsmonitor=false", *options, *args]
    try:
        child = subprocess.Popen(["/bin/sh", "-c", _WATCHED, "git", str(timeout + LATER), *argv], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment(root), start_new_session=True)
    except OSError as error:            # more filters than a command line can name, or no process to be had
        raise VpcError("failed", f"git could not be started: {error.strerror}.", {"reason": "failed"}) from None
    try:
        out, err = child.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        raise VpcError("timeout", f"git did not answer within {TIMEOUT} s.", {"reason": "failed"}) from None
    finally:
        with suppress(ProcessLookupError):
            os.killpg(child.pid, signal.SIGKILL)        # always: what git has started can outlive git
        child.wait()
        child.stdout.close()
        child.stderr.close()
    if child.returncode == 127:
        raise VpcError("not_supported", "git is not installed here.", {"reason": "no_git"})
    if child.returncode and _NOT_YOURS.search(err):
        raise VpcError("refused", "git does not read this folder, because it belongs to somebody else.",
                       {"reason": "not_yours"})
    return child.returncode, out


def _harmless(listed: bytes) -> list[str]:
    """What switches off every filter that the folder's own settings name. `listed`: scope NUL name NUL, again and again."""
    parts = listed.split(b"\0")
    filters: dict[bytes, bool] = {}                     # name of the filter -> only his own settings speak of it
    extended = False
    for scope, name in zip(parts[::2], parts[1::2], strict=False):       # an empty part stands after the last NUL
        own = scope.decode() in _OWN
        section, _, rest = name.partition(b".")
        if section == b"filter" and b"." in rest:
            which = rest.rpartition(b".")[0]
            filters[which] = own and filters.get(which, True)
        elif section == b"lfs" and rest.lower().startswith(b"extension.") and not own:
            extended = True                             # his own git-lfs would run what the folder writes there
    options = []
    for which, own in filters.items():
        if not own or extended:
            name = os.fsdecode(which)
            # Not `-c name=value`: git cuts that at the first "=", which may stand in the name of the filter itself.
            options += [f"--config-env=filter.{name}.clean=VPC_NONE", f"--config-env=filter.{name}.process=VPC_NONE",
                        f"--config-env=filter.{name}.required=VPC_FALSE"]
    return options


def run(root: str, *args: str, timeout: float = TIMEOUT) -> tuple[int, bytes]:
    """(exit code, output) of `git -C root …`. VpcError with extra.reason no_git | not_yours | failed."""
    code, listed = _call(root, [], ["config", "--show-scope", "--includes", "--name-only", "--list", "-z"], timeout)
    if code:
        raise VpcError("failed", "git cannot read the settings of this folder.", {"reason": "failed"})
    return _call(root, _harmless(listed), list(args), timeout)
