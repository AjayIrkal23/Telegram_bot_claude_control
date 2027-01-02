"""The programs and modules that stand in for the outside in the installer's tests (see installfakes.py)."""
import json
import subprocess
import sys
import types
from pathlib import Path

import vpc.common
import vpc.install

NAMES = ("systemctl apt-get apt-cache dpkg-query dpkg loginctl runuser gsettings systemd-analyze tmux chattr ip sudo "
         "systemd-run").split()

# one shell program under all those names; its folder holds `state/`, and `bin.dir` beside each link leads to it
FAKE = r'''#!/bin/sh
here=$(dirname "$(readlink -f "$0.dir")"); s=$here/state; name=${0##*/}
home=$(cat "$s/home" 2>/dev/null || echo home/u)
echo "$name $*" >> "$here/calls.log"
[ -f "$s/fail-$name" ] && { echo "$name: made to fail" >&2; exit 1; }
last=; for a; do last=$a; done
case $name in
systemctl)
    scope=; [ "$1" = --user ] && { scope=user-; shift; }
    unit=${last%.service}
    case $1 in
    enable) : > "$s/enabled/$scope$unit" ;;
    disable) rm -f "$s/enabled/$scope$unit"; case "$*" in *--now*) rm -f "$s/active/$scope$unit" ;; esac ;;
    start | restart) : > "$s/active/$scope$unit"
        if [ "$unit" = claude-rc-bot ]; then
            said=ok; [ -f "$s/bot-token-refused" ] && said=token
            mkdir -p "$here/../root/$home/.local/state/claude-rc-bot"
            echo "{\"pid\": 4242, \"state\": \"$said\", \"at\": $(date +%s)}" \
                > "$here/../root/$home/.local/state/claude-rc-bot/alive.json"
        fi ;;
    stop) rm -f "$s/active/$scope$unit" ;;
    show) [ -f "$s/active/$scope$unit" ] && echo 4242 || echo 0
        # a bot of before that dies a moment after its start: gone once somebody has looked at it
        [ -f "$s/old-dies" ] && [ "$unit" = claude-rc-bot ] \
            && ! grep -q /opt/vpc "$here/../root/etc/systemd/system/claude-rc-bot.service" \
            && rm -f "$s/active/$unit" ;;
    is-enabled) [ -f "$s/enabled/$scope$unit" ] && echo enabled || { echo disabled; exit 1; } ;;
    is-active) [ -f "$s/active/$scope$unit" ] && echo active || { echo inactive; exit 3; } ;;
    esac ;;
apt-get)
    how=$1; [ "$how" = -s ] && { how=simulate-$2; shift; }
    shift; skip=
    [ "$how" = simulate-install ] && [ -f "$s/upgrades" ] && echo "Inst libc6 [2.35] (2.36)"
    for a; do
        case $a in -o) skip=1; continue ;; -*) continue ;; esac
        [ -n "$skip" ] && { skip=; continue; }
        case $how in
        simulate-install) [ -f "$s/pkg/$a" ] || echo "Inst $a (1)" ;;
        simulate-remove) [ -f "$s/pkg/$a" ] && echo "Remv $a [1]"
            [ -f "$s/needs/$a" ] && echo "Remv $(cat "$s/needs/$a") [1]" ;;
        install) : > "$s/pkg/$a" ;;
        remove) rm -f "$s/pkg/$a" ;;
        esac
    done
    echo "0 upgraded, 0 newly installed" ;;
apt-cache) [ -f "$s/unknown/$2" ] && echo "  Candidate: (none)" || echo "  Candidate: 1" ;;
dpkg-query) [ -f "$s/pkg/$3" ] && printf 'install ok installed' || exit 1 ;;
loginctl) case $1 in enable-linger) : > "$s/linger" ;; disable-linger) rm -f "$s/linger" ;; esac ;;
runuser)
    shift 3; n=$#
    while [ "$n" -gt 0 ]; do
        a=$1; shift; n=$((n - 1))
        case $a in */calls_user.py) set -- "$@" "$here/user.py" "$a" ;; *) set -- "$@" "$a" ;; esac
    done
    exec "$@" ;;
gsettings)
    case $1 in
    get) cat "$s/extensions" 2>/dev/null || echo "@as []" ;;
    set) if [ "$4" = "[]" ]; then echo "@as []"; else echo "$4"; fi > "$s/extensions" ;;
    esac ;;
tmux) [ -f "$s/claude-sessions" ] || exit 1 ;;
sudo) [ -f "$s/wrong-password" ] && exit 1; [ "$1" = -A ] && shift; exec "$@" ;;
systemd-run) read -r line; echo "$line" > "$here/asked.json"; echo '{"ok": true}' ;;
esac
exit 0
'''

USER = '''import sys
sys.path[:0] = [{vpc!r}, {top!r}, {tests!r}]
import installfakes_parts
installfakes_parts.user_process()
'''


def _module(name: str, **parts) -> types.ModuleType:
    made = types.ModuleType(name)
    made.__dict__.update(parts)
    return made


def standins(told: list, facts: dict) -> dict:
    """name -> module, for what other packages write."""
    def note(what):
        return lambda *given: told.append((what, *given))

    return {
        "line": _module("line", read=lambda text, now=None: json.loads(text.removeprefix("line:"))),
        "telegram": _module("telegram", me=lambda token: {"id": 1}, dress=note("dress"), forget=note("forget"),
                            say=note("say")),
        "verify": _module("verify", one=lambda id, build="": {"state": "works", "why": "", "id": id},
                          tests=lambda facts_, answers: [{"id": "root", "state": "works"}]),
        "facts": _module("facts", facts=lambda root: dict(facts)),
        "page": _module("page", page_json=lambda me, peers, build, changes, bot, caa, home: {"me": me, "build": build},
                        manifest=lambda me, others, shots, first=None: {"name": me["name"]}),
        "code_hash": _module("code_hash", code_hash=lambda folder: "h" * 64),
    }


def install_standins(monkeypatch, told: list, facts: dict) -> None:
    for name, made in standins(told, facts).items():
        package = vpc.common if name in ("page", "code_hash") else vpc.install
        monkeypatch.setitem(sys.modules, f"{package.__name__}.{name}", made)
        monkeypatch.setattr(package, name, made, raising=False)


def fake_venv(argv: list) -> bool:
    """`python3 -m venv` without the seconds and the network that a real one and its pip take."""
    if argv[:3] != ["/usr/bin/python3", "-m", "venv"]:
        return False
    bin_ = Path(argv[3]) / "bin"
    bin_.mkdir(parents=True)
    (bin_ / "pip").write_text('#!/bin/sh\necho ok > "$(dirname "$0")/../installed"\n')
    (bin_ / "pip").chmod(0o755)
    return True


def user_process() -> None:
    """What the fake runuser starts instead of calls_user.py: the same file, with the stand-ins in it."""
    sys.argv = sys.argv[1:]
    import install.calls_user as real

    for name, made in standins([], {}).items():
        sys.modules[f"install.{name}"] = made
    sh = real.User.sh

    def with_fake_venv(user, argv, timeout=60, check=False):
        return subprocess.CompletedProcess(argv, 0, "", "") if fake_venv(argv) else sh(user, argv, timeout, check)

    real.User.sh = with_fake_venv
    sys.exit(real.main())
