#!/usr/bin/env python3
"""The real web.py and Setup on a made-up PC (fake_pc.py) with a run that does nothing (fake_run.py), for look.mjs. It
changes nothing on this PC and sends nothing anywhere. Not shipped. One line on its input, one on its output:
  scene <json>     a new start: {"scene", "do"?, …}; answers the address
  do <word> [x]    tap (Start is tapped) · ok, failed, stopped, back (how the run ends) · step <n> · phone (one connected)
                   · tried (what was slow has answered) · asks <pin> · free (nothing runs any more)
                   · stranger (another program took the port)
  values           what the pages may type, by name
  words            the sentences of the program that somebody has to see once
  end"""
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

VPC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VPC.parent))

import fake_pc  # noqa: E402
import fake_run  # noqa: E402
import fake_words  # noqa: E402

from vpc.install import web  # noqa: E402
from vpc.install.releasefile import Release  # noqa: E402
from vpc.install.session import App  # noqa: E402
from vpc.install.setup import Setup  # noqa: E402

PHONE = {"id": "d1", "label": "Ajay"}
OWN = tempfile.TemporaryDirectory(prefix="vpc-standin-", ignore_cleanup_errors=True)      # one for all scenes, gone at the end


def folder() -> Path:
    return Path(tempfile.mkdtemp(dir=OWN.name))


def release(build: str = "2026-12-25.1") -> Release:
    return Release(build, VPC, {}, json.loads((VPC / "changes.json").read_text("utf-8")))


class Bench:
    """One start of the program after the other; `out` is Telegram, the server and the network of all of them."""

    def __init__(self):
        self.out, self.app, self.launch, self.setup = fake_pc.Outside(), None, None, None
        self.found, self.wanted = {}, {}
        self.out.put()

    def scene(self, wanted: dict) -> str:
        if self.launch:
            self.launch.leave()
        root, self.wanted = folder(), wanted
        found = self.found = fake_pc.make(wanted.get("scene", "new"), root) | wanted.get("facts", {})
        self.out.__init__()
        self.out.stops, self.out.dns = wanted.get("stops", []), wanted.get("dns", [])
        self.out.planned, self.out.slow = wanted.get("planned", ""), wanted.get("slow", 0)
        setup = Setup(release(wanted.get("build", "2026-12-25.1")), root, look=lambda: dict(found), sock="/nowhere/sock",
                      run=self.program, staging=wanted.get("staging", False),
                      launch=lambda *args, **more: self.launch(*args, **more))
        self.launch, self.setup = fake_run.Launcher(setup, wanted), setup
        if wanted.get("again"):                     # the program is opened again while its run goes on
            setup.kind = wanted["again"]
            answers = {key: fake_pc.values().get(str(one)[1:], one) for key, one in wanted.get("answers", {}).items()}
            if found.get("installed") is None and setup.kind == "new":
                answers = {"name": "girni", "shared": {"who": "no"}, "server": fake_pc.server_line(),
                           "bot": {"keep": True}, "owner": 7, "folders": found["folders"],
                           "bot_username": "girni_pc_bot", "bot_id": 4242} | answers
            setup.answers |= answers
            setup.remote = self.launch(setup.kind, "docketrun", answers, {"host": "pc-k3v9.example.org"},
                                       wanted.get("staging", False), False)
            if wanted.get("ends"):
                self.launch.run.end(wanted["ends"])
        if wanted.get("breaks"):                    # a fault of the program itself
            setup.check = lambda *_: 1 / 0
        return self.open(setup, wanted.get("terminal", False))

    def open(self, setup, terminal: bool) -> str:
        if terminal:                                # the password will be asked in the terminal (sudo), not in a window
            real = setup.open
            setup.open = lambda: (said := real()) | {"facts": said["facts"] | {"terminal": True}}
        self.app.setup = setup
        return self.app.new_key()

    def program(self, argv, **_):
        """Every program says no, but systemd about the old bot after a removal: what it had before the setup (a start
        that broke left it still), or what the scene tells in `bot`."""
        had = self.found.get("old_bot_was") or {"enabled": True, "active": True}
        if str(self.wanted.get("broke", "")).startswith("Starting your old bot"):
            had = had | {"active": False}
        had = self.wanted.get("bot", had)
        said = {"is-enabled": had["enabled"] and "enabled", "is-active": had["active"] and "active",
                "show": had["active"] and "7"}.get(argv[1]) if argv[-1] == "claude-rc-bot" else ""
        return subprocess.CompletedProcess(argv, 0 if said else 1, said or "", "")

    def do(self, word: str, rest: str) -> None:
        run = self.launch.run
        if word == "tap":
            self.out.tapped = True
        elif word in ("ok", "failed", "stopped", "back"):
            run.end(word)                           # what the program finds afterwards: only a removal stays broken off
            self.found["run"] = fake_pc.RUN | {"kind": "remove"} if (word, run.kind) == ("failed", "remove") else None
        elif word == "step":
            run.go(int(rest))
        elif word == "phone":
            fake_run.Tried.phones = [PHONE]
        elif word == "tried":
            fake_run.Tried.slow.set()
        elif word == "asks":
            threading.Thread(target=lambda: (run.wait_secret(rest), run.go(8)), daemon=True).start()
        elif word == "free":
            self.out.stops = []
        elif word == "stranger":
            self.app.proof = b"0" * 16
        else:
            raise ValueError(word)


def main() -> None:
    bench = Bench()
    bench.app = App(Setup(release(), folder(), sock="/nowhere/sock", look=lambda: dict(fake_pc.FACTS)), folder(),
                    "2026-12-25.1", seat="standin")
    listening = web.server(bench.app)
    for line in sys.stdin:
        word, _, rest = line.strip().partition(" ")
        if word == "end":
            break
        try:
            if word == "scene":
                said = bench.scene(json.loads(rest))
            elif word == "values":
                said = json.dumps(fake_pc.values())
            elif word == "words":
                said = json.dumps(fake_words.wanted())
            else:
                bench.do(*(rest.split(" ", 1) + [""])[:2])
                said = "ok"
        except Exception as error:                  # noqa: BLE001 - a fault of the bench is told, not waited for
            said = f"fault {type(error).__name__}: {error}"
        print(said, flush=True)
    listening.shutdown()
    listening.server_close()
    OWN.cleanup()
    os._exit(0)                                     # a run that waits for a secret would wait on


if __name__ == "__main__":
    main()
