"""A made-up PC whose systemctl tells the truth: a service needs its unit file, a start of one that runs does nothing,
it keeps the program that it was started from, and a boot starts what is enabled. It is read by the real facts() and
run as the root part runs. No tests in here."""
import importlib
import json
import os
import runpy
import subprocess

import installfakes
import pytest
from installfakes import HOME, PASSWORD, PIN, PROGRAM, Bench, answers

from vpc.install import prepare, rootpart, state
from vpc.install.serve import Running

FACTS = importlib.import_module("vpc.install.facts")       # before the stand-ins take its place
runner = importlib.import_module("vpc.install.run")
UNITS = (("", "claude-rc-bot"), ("", "vpc-root"), ("user-", "vpc-agent"))

SYSTEMCTL = r'''systemctl)
    scope=; [ "$1" = --user ] && { scope=user-; shift; }
    unit=${last%.service}; r=$here/../root
    if [ -n "$scope" ]; then file=$r/$home/.config/systemd/user/$unit.service
    else file=$r/etc/systemd/system/$unit.service; fi
    case $1 in
    enable) [ -f "$file" ] || exit 1; : > "$s/enabled/$scope$unit" ;;
    disable) rm -f "$s/enabled/$scope$unit"; case "$*" in *--now*) rm -f "$s/active/$scope$unit" ;; esac ;;
    start | restart | try-restart)
        [ -f "$file" ] || { echo "Unit $unit.service not found." >&2; exit 5; }
        [ "$1" = start ] && [ -f "$s/active/$scope$unit" ] && exit 0
        [ "$1" = try-restart ] && { [ -f "$s/active/$scope$unit" ] || exit 0; }
        if [ "$unit" = claude-rc-bot ] && ! grep -q /opt/vpc "$file"; then
            echo old > "$s/active/$unit"; [ -f "$s/dies" ] && : > "$s/dying"
        else echo ours > "$s/active/$scope$unit"; rm -f "$s/dying"; fi
        if [ "$unit" = claude-rc-bot ]; then
            said=ok; [ -f "$s/bot-token-refused" ] && said=token
            mkdir -p "$r/$home/.local/state/claude-rc-bot"
            echo "{\"pid\": 4242, \"state\": \"$said\", \"at\": $(date +%s)}" \
                > "$r/$home/.local/state/claude-rc-bot/alive.json"
        fi ;;
    stop) rm -f "$s/active/$scope$unit" ;;
    show) [ -f "$s/active/$scope$unit" ] && echo 4242 || echo 0
        # one that dies a moment after its start is gone once somebody has looked at it
        [ "$unit" = claude-rc-bot ] && [ -f "$s/dying" ] && rm -f "$s/dying" "$s/active/$unit" ;;
    is-enabled) [ -f "$s/enabled/$scope$unit" ] && echo enabled || { echo disabled; exit 1; } ;;
    is-active) [ -f "$s/active/$scope$unit" ] && echo active || { echo inactive; exit 3; } ;;
    esac ;;
'''
START, END = installfakes.FAKE.index("systemctl)\n"), installfakes.FAKE.index("apt-get)\n")


class Cut(BaseException):
    """The power is gone: nothing catches it."""


class PC(Bench):
    def __init__(self, folder, monkeypatch, old: tuple | None = (True, True)):
        """`old`: (enabled, running) of the bot that was there before, None for none."""
        super().__init__(folder, monkeypatch)
        (self.fakes / "fake").write_text(installfakes.FAKE[:START] + SYSTEMCTL + installfakes.FAKE[END:])
        for path, text in (("/etc/os-release", 'ID=ubuntu\nVERSION_ID="24.04"\n'), ("/etc/machine-id", "0123\n"),
                           ("/usr/bin/gnome-shell", "x"), ("/run/systemd/system/x", ""),
                           ("/var/lib/dpkg/lock-frontend", "")):
            self.put(path, text)
        self.monkeypatch = monkeypatch
        monkeypatch.setenv("SUDO_USER", "u")
        monkeypatch.setattr(FACTS, "_who", lambda root: ("u", os.getuid(), os.getgid(), HOME, "/bin/sh"))
        monkeypatch.setattr(vpc_facts(), "facts", lambda root: FACTS.facts(root, self.says))
        if old:
            self.old_bot()
            for name, on in zip(("enabled", "active"), old):
                if not on:
                    (self.state / name / "claude-rc-bot").unlink()
                elif name == "active":
                    (self.state / name / "claude-rc-bot").write_text("old\n")

    def says(self, argv, **_):
        """What facts() and the end line hear from this PC, as his user."""
        out, scope = "", "user-" if "--user" in argv else ""
        words = [one for one in argv if one != "--user"]
        if words[0] == "systemctl" and words[1] in ("is-enabled", "is-active"):
            folder, yes, no = ("enabled", "enabled", "disabled") if words[1] == "is-enabled" else \
                ("active", "active", "inactive")
            out = yes if (self.state / folder / (scope + words[2])).exists() else no
        elif argv[0] == "systemctl" and argv[1] == "show":
            out = "4242" if (self.state / "active" / argv[-1]).exists() else "0"
            if argv[-1] == "claude-rc-bot" and (self.state / "dying").exists():
                (self.state / "dying").unlink()
                (self.state / "active/claude-rc-bot").unlink(missing_ok=True)
        else:
            out = {"id": "u sudo", "gnome-shell": "GNOME Shell 46.2", "dpkg": "amd64" if "-architecture" in argv[-1]
                   else ""}.get(argv[0], "")
        return subprocess.CompletedProcess(argv, 0, out, "")

    def go(self, kind: str, told: dict | None = None, resume: str = "", staging: bool = False):
        """One run as the root part carries it out. `resume`: "on" or "back" after a cut."""
        ctx = self.ctx()
        if told is None:
            told = answers() if kind == "new" else {"name": "two"} if kind == "change:name" else {}
        msg = {"kind": "resume" if resume else kind, "user": "u", "answers": {"back": True} if resume == "back" else
               {} if resume else told, "front": None if resume else told.get("front"), "staging": staging,
               "purge": False}
        rootpart.hide(ctx, msg)
        program = self.path(PROGRAM if kind in ("new", "update") else "/opt/vpc")
        kind_, facts, found, todo = prepare.prepare(ctx, msg, program)
        if not resume:
            prepare.keep_answers(ctx, msg)
        running = Running(kind_, ctx, facts, found, todo)
        running.given = {"pin": PIN, "password": PASSWORD}
        self.rows, self.began, self.running = running.rows, facts, running
        return rootpart.carry_out(ctx, running, todo, running.say, bool(resume), resume == "back")

    def cut(self, kind: str, say: str, **more) -> None:
        """The power goes right after the step that he reads as `say`, and the PC boots."""
        real = runner.perform

        def broken(ctx, do, told=lambda line: None):
            real(ctx, do, told)
            if do.say == say:
                raise Cut

        self.monkeypatch.setattr(runner, "perform", broken)
        try:
            with pytest.raises(Cut):
                self.go(kind, **more)
        finally:
            self.monkeypatch.setattr(runner, "perform", real)
        self.boot()

    def boot(self) -> None:
        for one in (self.state / "active").iterdir():
            one.unlink()
        program, journal = self.path("/usr/local/lib/vpc-setup-boot"), state.folder(self.root) / "journal"
        if program.is_file() and journal.is_file() and (self.state / "enabled/vpc-setup-boot").exists():
            runpy.run_path(str(program), run_name="boot")["main"](str(journal))
        for scope, name in UNITS:
            if (self.state / "enabled" / (scope + name)).exists():
                subprocess.run([str(self.bin / "systemctl"), *(["--user"] if scope else []), "start", name],
                               env={"PATH": f"{self.bin}:/usr/bin:/bin"}, check=False, capture_output=True)

    def unit(self, name: str = "claude-rc-bot", scope: str = "") -> str:
        """"old enabled running:old", "- disabled stopped": whose unit, whether it starts with the PC, what runs."""
        path = self.path(f"{HOME}/.config/systemd/user/{name}.service" if scope else
                         f"/etc/systemd/system/{name}.service")
        whose = "-" if not path.is_file() else \
            "old" if name == "claude-rc-bot" and "/opt/vpc" not in path.read_text() else "ours"
        ran = self.state / "active" / (scope + name)
        return (f"{whose} {'enabled' if (self.state / 'enabled' / (scope + name)).exists() else 'disabled'} "
                f"{'running:' + ran.read_text().strip() if ran.exists() else 'stopped'}")

    def units(self) -> list:
        return [self.unit(name, scope) for scope, name in UNITS]

    def by_hand(self, on: bool) -> None:
        for what in ("enable", "start") if on else ("disable", "stop"):
            subprocess.run([str(self.bin / "systemctl"), what, "claude-rc-bot"],
                           env={"PATH": f"{self.bin}:/usr/bin:/bin"}, check=True)

    def note(self):
        return (state.read_state(self.root) or {}).get("old_bot_was")

    def setup_json(self) -> dict:
        return json.loads(self.path("/etc/vpc/setup.json").read_text())

    def dead_setup(self) -> None:
        """A first setup whose new bot does not live: his own unit is in place again."""
        (self.state / "bot-token-refused").touch()
        assert self.go("new").ok
        (self.state / "bot-token-refused").unlink()


def vpc_facts():
    """The stand-in module that the root part reads facts from (installfakes.install_standins)."""
    import vpc.install
    return vpc.install.facts
