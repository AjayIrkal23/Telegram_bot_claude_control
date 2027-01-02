"""The setup as the page and the terminal see it (contracts 28.5, 30.4): where it stands, what can be chosen, the
summary and the run. The answers are taken in answering.py; what a run does is in the root part, and its methods go
there over the socket (remote.py)."""
import subprocess
from pathlib import Path

from . import installed, plan, qr, questions, remote, shown, state
from . import facts as looked
from .answering import NOTHING, Answering, Refused
from .probes import Probes
from .steps.want import CHANGES

CHOICES = ("new", "update", "resume", "repair", "golive", "back", "bot-back", "check", "remove", *CHANGES)
NEEDED = ("name", "shared", "from_shared", "server", "bot", "owner", "folders")


class Setup(Answering):
    def __init__(self, release, root: Path = Path("/"), run=subprocess.run, look=None, launch=remote.launch,
                 sock: str = remote.SOCK, staging: bool = False):
        self.release, self.root, self.staging = release, Path(root), staging
        self.look, self.programs = look or (lambda: looked.facts(self.root, run)), run
        self.launch, self.sock = launch, sock
        self.kind, self.purge, self.remote = "", False, None
        self.answers: dict = {}
        self.facts = self.look()
        self.front = self._saved_front()
        self.token: str | None = None
        self.seen: dict = {"_confirmed": set()}          # what only the checks need; none of it goes out
        self.nonce, self.number, self.unhooked = "", "", ""
        self._attach()

    # ---- where the program stands

    def _attach(self) -> None:
        """A second start shows the run that is there, to its end."""
        try:
            there = remote.Remote(self.sock, patience=0)
            self.kind = there.state().get("kind", "")
            self.remote = there
        except (remote.Refused, OSError):           # OSError: the socket of another user's run is not his to open
            pass

    def _kind(self) -> str:
        return self.kind or ("" if self.facts.get("installed") else "new")

    def refusal(self) -> str | None:
        """Why this PC cannot be set up (adding-a-pc.md 3.1)."""
        return looked.refusal(self.facts)

    def state(self) -> dict:
        if self.remote:
            try:
                return self.remote.state()
            except remote.Refused:
                self.remote, self.facts = None, self.look()
        run = self.facts.get("run")
        if run:
            return {"at": "broken"} | {key: run.get(key) for key in ("kind", "step", "of", "say", "direction")}
        if self.kind or not self.facts.get("installed"):
            return {"at": "questions", "kind": self._kind()}
        return {"at": "menu", "kind": ""}

    def open(self) -> dict:
        if not self.remote:
            self.facts = self.look()
        names = list((questions.invitation(self.answers) or {}).get("names", []))
        found, about = self.facts.get("installed"), None
        if found:
            about = found | {"line": installed.title(self.facts),
                             "menu": installed.menu(self.facts, self.release, self.root)}
        asks = {"terminal": remote.asking() == ["sudo"]}       # for "Type your password in the terminal window."
        return {"state": self.state(), "facts": shown.facts(self.facts, self.refusal(), names) | asks,
                "questions": self.questions(), "installed": about}

    def questions(self) -> list[dict]:
        proposed = questions.proposed(self.facts)
        invite = questions.invitation(self.answers)
        if invite and invite.get("login"):
            proposed["login"] = {"how": "join"}
        return [shown.question(one, self.answers.get(one.id, proposed.get(one.id)))
                for one in questions.asked(self._kind(), self._private(), self.answers)]

    # ---- the summary

    def plan(self, answers: dict) -> dict:
        kind = self._kind()
        if not kind:
            raise Refused("Choose what to do first.")
        answers = answers or {}
        if "packages" in answers:                       # the ticks of a removal
            self.answers["packages"] = [str(one) for one in answers["packages"]]
        for id in (one for one in questions.ORDER if one in answers):   # all again, in their order
            value = shown.unmask(id, answers[id], self.answers.get(id))
            if id == "owner" and value == self.answers.get(id):
                continue
            result = self.check(id, value)
            if not result["ok"]:
                raise Refused(result["text"], id)
        asked = [one["id"] for one in self.questions()]
        for id in asked:
            if id in NEEDED and id not in self.answers:
                raise Refused(f"One answer is missing: {id}.", id)
        if "login" in asked:
            self.answers.setdefault("login", {"how": "later"})
        for id in (one for one in ("name", "login") if one in asked and one in self.answers):
            found = questions.check(id, self.answers[id], self.answers, self._private())   # what was changed since
            if not found["ok"]:
                raise Refused(found["text"], id)
        return self._summary(kind)

    def run_answers(self) -> dict:
        asked = [one["id"] for one in self.questions()]
        keys = [*asked, "packages"] + (["bot_username", "bot_id"] if "bot" in asked else [])
        out = {key: self.answers[key] for key in keys if key in self.answers}
        if "owner" in asked and self.nonce:
            out["setup_nonce"] = self.nonce
        if self.kind == "remove":
            out.setdefault("packages", [])              # 28.6: without a tick of his they stay
        return out

    def _summary(self, kind: str) -> dict:
        answers = self.run_answers()
        kept = self.facts.get("kept") or {}
        planning = self.facts | {"peers": self.facts.get("peers") or {}, "release_root": str(self.release.root),
                                 "kept_full": {"host": kept.get("host")} if kept else None}
        told = answers | {"front": self.front or {}, "staging": self.staging, "purge": self.purge}
        todo = plan.plan(kind, told, planning, self.release)
        out = installed.removal(self.facts, self.purge) if kind == "remove" else {
            "groups": plan.groups(told, planning | {"kind": kind}, todo),
            "packages": next((list(do.args["names"]) for do in todo if do.call == "apt"), [])}
        if kept.get("pin") and not answers.get("pin"):
            for group in (one for one in out["groups"] if one["title"] == "PIN and login"):
                group["rows"][0] = "PIN: the one of before stays"
        if kind == "update" or kind == "golive" and (self.facts.get("installed") or {}).get("staging"):
            look = Probes(self.root, self.programs)                 # both stop the service of the user
            if planned := look.restart_planned():
                raise Refused(planned)
            out["stops"] = look.running()
        return out |{"steps": [{"n": n, "say": do.say, "root": do.root} for n, do in enumerate(todo, 1)],
                      "changes": list((self.release.changes or [{}])[0].get("what") or [])}

    # ---- the run

    def choose(self, what: str, purge: bool = False) -> dict:
        if what not in CHOICES:
            raise Refused("The setup does not know that.", "unknown")
        if self.remote_runs():
            raise Refused(remote.BUSY, "busy")
        if self.remote and self.facts.get("run"):       # the run that has ended may have put it back
            self.facts = self.look()
        broken = self.facts.get("run")
        if broken and what not in ("resume", "back", "check"):
            raise Refused(state.broken(broken))
        if what in ("resume", "check") or (what == "back" and broken):
            self._start_run("check" if what == "check" else "resume", {"back": True} if what == "back" else {})
            self.kind = (broken or {}).get("kind") or "check"
            return self.open()
        self.remote = None
        if what != self.kind and what.startswith("change:"):
            self.answers, self.token, self.seen = {}, None, {"_confirmed": set()}
        self.kind, self.purge = what, bool(purge)
        return self.open()

    def remote_runs(self) -> bool:
        return bool(self.remote) and self.state().get("at") == "running"

    def _start_run(self, kind: str, answers: dict, front: dict | None = None, purge: bool = False) -> None:
        try:
            self.remote = self.launch(kind, self.facts["user"], answers, front, self.staging, purge, sock=self.sock)
        except remote.Refused as error:
            raise Refused(str(error), "password" if str(error) == remote.PASSWORD else "refused") from None

    def run(self) -> None:
        kind = self._kind()
        if not kind:
            raise Refused("Choose what to do first.")
        if run := self.facts.get("run"):
            raise Refused(state.broken(run))
        self._start_run(kind, self.run_answers(), self.front, self.purge)

    def _there(self):
        if not self.remote:
            raise Refused(remote.NOT_RUNNING)
        return self.remote

    def progress(self, after: int = 0, wait: float = 0) -> dict:
        found = self._there().progress(after, wait)
        secret = {"pin": self.answers.get("pin"), "password": (self.answers.get("login") or {}).get("password")}
        if secret.get(found.get("asks")):               # this program was told it, so he is not asked twice
            self.remote.secret(found["asks"], secret[found.pop("asks")])
        if found.get("ended") not in (None, "ok") and self.unhooked:
            found["note"] = f"The webhook at {self.unhooked} was removed; nothing else was changed."
        if found.get("ended") == "ok" and self.kind == "remove" and "done" not in found:   # the root part's is truer
            found["done"] = installed.removed(self.facts, installed.bot_now(self.root, self.programs), found.get("rows") or ())
        return found

    def webhook_gone(self) -> str:
        """28.4: named at every end that is not done."""
        return f"The webhook at {self.unhooked} was removed." if self.unhooked else ""

    def parting(self) -> tuple[str, int]:
        """(what is true about this PC, the exit code) when he leaves in the middle."""
        at = self.state().get("at") if self.remote else None
        if at == "running":
            return "The setup goes on without this window.", 3
        if at == "done":
            return "What was done stays.", 0
        return f"{NOTHING} {self.webhook_gone()}".strip(), 3

    def stop(self) -> None:
        self._there().stop()

    def tests(self) -> dict:
        there = self._there().tests()
        server = self.answers.get("server")
        app = not (isinstance(server, dict) and server.get("no_address")) and \
            (bool(server) or (self.facts.get("installed") or {}).get("form") == "app")
        staging = self.kind != "golive" and bool(self.staging or (self.facts.get("installed") or {}).get("staging"))
        name = self.answers.get("name") or (self.facts.get("installed") or {}).get("name") or "This PC"
        left = shown.left(self.facts, self.answers, app, "token" in (self.answers.get("bot") or {}), self.kind or "new")
        if app and not staging:
            left += Probes(self.root, self.programs).dns_left()
        return {"rows": there["rows"], "app": app, "staging": staging, "name": name,   # a page that was loaded again asks
                "left": left + there.get("stays", [])}

    def retest(self, id: str) -> dict:  # noqa: A002 - the name of contracts 30.4
        return self._there().retest(id)

    def pair(self) -> dict:
        found = self._there().pair()
        return found | {"qr": qr.rows(found["code"])}

    def log(self) -> str:
        if self.remote:
            return self.remote.log()
        try:
            return (self.root / "var/lib/vpc-setup/setup.log").read_text("utf-8", "replace")
        except OSError:
            return ""

    def end(self) -> None:
        if self.remote_runs():
            raise Refused("The setup is still running.", "busy")
        if self.remote:
            try:
                self.remote.end()
            except remote.Refused:
                pass
        self.remote = None
