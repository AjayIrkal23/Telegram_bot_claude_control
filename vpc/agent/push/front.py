"""What holds a terminal in front of its shell (contracts 19.1: a command that ran has ended). tmux names bash for
./build.sh, for bash build.sh and for a subshell, just as for a shell that waits; the system knows the difference."""
import os

SHELLS = {"bash", "zsh", "sh", "fish", "dash"}
_FORKED = 0x40          # PF_FORKNOEXEC: a subshell is a copy of its shell that has started no program of its own
# Where `systemd-run --scope` puts a terminal: one of root, and one of the user.
SLICES = ("/sys/fs/cgroup/system.slice",
          f"/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service/app.slice")


def _read(path: str) -> str:
    try:
        with open(path, "rb") as file:
            return file.read().decode(errors="replace")
    except OSError:                     # it has just ended
        return ""


def _stat(pid) -> list[str]:
    """[state, parent, group, session, tty, group in front, flags, …]; the name before them may hold anything."""
    return _read(f"/proc/{pid}/stat").rpartition(")")[2].split()


def _members(term: str) -> list[str]:
    """The processes in the scope of a terminal (contracts 13: one scope each)."""
    return " ".join(_read(f"{place}/vpcterm-{term}.scope/cgroup.procs") for place in SLICES).split()


def in_front(shell, otherwise: str) -> str:
    """The name of what runs in front of this shell; "" when it waits, or another shell at its prompt does.
    otherwise: what tmux names, for a pipeline whose first program has ended."""
    own = _stat(shell)
    if not own or own[5] in ("-1", own[2]):
        return ""
    leader = own[5]
    stat = _stat(leader)
    if not stat:
        return otherwise
    name = _read(f"/proc/{leader}/comm").rstrip("\n")
    words = _read(f"/proc/{leader}/cmdline").split("\0")
    if name in SHELLS and not int(stat[6]) & _FORKED and all(word.startswith("-") for word in words[1:] if word):
        return ""
    if len(name) == 15:                 # the system keeps no more of a long file name
        name = next((base for word in words if (base := os.path.basename(word)).startswith(name)), name)
    return name


def holders(named: dict[str, str]) -> dict[str, str]:
    """{terminal: name} of what is in front of the shells of these terminals; named: what tmux names for each.
    The shell of a terminal is the oldest process of its scope that leads a session with a tty: a `script` or a tmux
    that is started in it leads one too."""
    held = {}
    for term, name in named.items():
        leaders = [(int(stat[19]), pid) for pid in _members(term)
                   if len(stat := _stat(pid)) > 19 and stat[3] == pid and stat[4] != "0"]
        if leaders and (found := in_front(min(leaders)[1], name)):
            held[term] = found
    return held
