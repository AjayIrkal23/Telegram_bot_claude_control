"""A run that does nothing, for standin.py: the real steps of the plan and the real `Running` and `verify`, only that
the steps go on when they are told to, and what is tried at the end answers from a table. Not shipped."""
import threading
import time
from types import SimpleNamespace

from vpc.install import botcheck, plan, reach, remote, verify
from vpc.install.probes import CERT, FOREIGN, TAKEN
from vpc.install.run import NOT_BACK, SHUTDOWN
from vpc.install.screenprobe import SIGN_OUT
from vpc.install.serve import Running

CODE = "AAAAABBBBBCCCCCDDDDDEEEEEF"
SAYS = ("Copying this version and checking it", "Making the programs in your home folder", "Making /etc/vpc",
        "Installing the packages from Ubuntu", "Building the bot's folder", "Noting the address",
        "Setting up the services", "Starting the root service", "Starting the service of your user",
        "Handing the bot over", "Writing the list of your PCs", "Telling you in the chat")
FAILED = ("pip could not reach pypi.org after three tries, so the programs of the bot could not be put together. Look "
          "whether this PC reaches the internet, then try again.")
LOG = "".join(f"06:{n:02} step {n}: {say}\n" for n, say in enumerate(SAYS, 1)) + \
    "06:13 pip: " + "Retrying after connection broken by NewConnectionError " * 3 + "\n06:13 putting back step 3\n"
# What each line of the end page can answer; `fails` and `more` are two evenings on which everything went wrong.
TABLES = {
    "works": {},
    "waits": {"bot": ("waits", botcheck.NO_TELEGRAM), "front": ("waits", "Your server takes this PC; the service of "
              "your user has no link yet."), "cert": ("fails", CERT), "screen": ("fails", SIGN_OUT)},
    "fails": {"bot": ("fails", TAKEN.format("hooks.automation.example.com")), "root_service": (
        "fails", "vpc-root.service: Main process exited, code=exited, status=1/FAILURE"),
        "agent_service": ("fails", "The service of your user does not answer."), "front": ("fails", reach.REFUSED[""]),
        "cert": ("fails", CERT), "page": ("fails", "The page does not answer."), "screen": (
            "fails", "No picture came within 10 seconds.")},
    "more": {"bot": ("fails", FOREIGN), "front": ("fails", reach.REFUSED["full"]), "page": (
        "fails", "The page is of version 2026-12-24.1, not 2026-12-25.1."), "cert": ("fails", CERT)},
    "third": {"bot": ("fails", botcheck.NO_TOKEN), "root_service": ("fails", "vpc-root does not run."), "front": (
        "fails", "The server is not set."), "page": ("fails", "The page does not name its scripts."), "screen": (
            "fails", "The screen part could not be started.")},
    "fourth": {"bot": ("fails", botcheck.NOT_STARTED), "page": ("fails", "The page loads but does not start."),
               "cert": "breaks", "listed": (["mercy"], False)},
    "fifth": {"page": ("fails", "The page is not the one of this version: assets/app.js."), "listed": OSError()},
}


class Tried:
    """In the place of `Probes`: what is tried at the end, from the table of the scene."""
    table: dict = {}
    facts: dict = {}
    phones: list = []
    form, staging, login, joining, names, slow = "app", False, False, None, [], None

    def __init__(self, *_):
        cls = type(self)
        self.setup = {"form": cls.form, "staging": cls.staging}
        self.agent, self.page_settings, self.root = {"host": cls.host}, {"bot": "girni_pc_bot"}, None

    host = "pc-k3v9.example.org"

    def admin(self, cmd: str) -> dict:
        return {"rows": self.phones} if cmd == "devices" else {"login": self.login, "joining": self.joining or {}}

    def listed(self):
        if self.slow:
            self.slow.wait(30)
        found = self.table.get("listed", (self.names, True))
        if isinstance(found, OSError):
            raise found
        return found

    def __getattr__(self, name):
        def tried():
            if self.slow:
                self.slow.wait(30)
            found = self.table.get(name, ("works", ""))
            if found == "breaks":
                raise OSError
            return found
        return tried


class Run(Running):
    """`go(n)`: the step before n are done, n runs. `end`: how it ends."""

    def go(self, n: int, line: str = "") -> None:
        for at in range(1, min(n, len(self.rows) + 1)):
            if self.rows[at - 1]["state"] != "done":
                self.say(at, "done", "")
        if n <= len(self.rows):
            self.say(n, "running", line)

    def end(self, how: str) -> None:                # noqa: A003 - Remote has a method of this name too
        at = next((row["n"] for row in self.rows if row["state"] in ("running", "back")), 1)
        error = self.reason if how == "failed" else ""
        if how == "ok":
            self.go(len(self.rows) + 1)
            for row in self.rows:                   # a step that the run goes on after (`soft` in the plan)
                if row["say"] == self.broke:
                    self.say(row["n"], "failed", "Job for claude-rc-bot.service failed.")
        else:
            if how == "failed":
                self.say(at, "failed", self.reason)
            if self.kind != "remove" and self.reason != SHUTDOWN:         # as run.run: the step that failed goes back too
                for n in range(at, 0, -1):          # "not all back": the failed step's own way back did not work
                    self.say(n, "failed" if n == at and not self.back else "back", "")
            if how == "back" and self.twice:        # the second try did not bring all back either (run.resume)
                error = NOT_BACK.format(f"the step '{self.rows[at - 1]['say']}'")
            self.stopped.set() if how == "stopped" else self.stopped.clear()
        nothing_to_undo = self.kind == "remove" or self.reason == SHUTDOWN                 # as rootpart.carry_out
        self.end_run(how == "ok", error, None if nothing_to_undo else self.back)

    def pair(self) -> dict:
        return {"code": CODE, "expires": int(time.time()) + self.lasts}

    lasts, reason, back, broke, twice = 600, FAILED, True, None, False
    last, turn = None, threading.Lock()             # the rows of `verify` belong to one run, and a closed page still asks

    def tests(self) -> dict:
        with Run.turn:
            return super().tests() if self is Run.last else {"rows": []}

    def retest(self, id: str) -> dict:              # noqa: A002 - as in serve.py
        with Run.turn:
            return super().retest(id) if self is Run.last else {"id": id, "say": "", "state": "works"}

    def takes_over(self) -> None:
        """The checks of the run before end first: they would write into the rows of this one."""
        if Tried.slow:
            Tried.slow.set()
        with Run.turn:
            Run.last = self
        for thread in threading.enumerate():
            if thread.name.endswith("(_fill)"):
                thread.join()
        verify.ROWS.clear()


def log() -> SimpleNamespace:
    return SimpleNamespace(scrub=lambda text: text, hide=lambda text: None, text=lambda: LOG)


class Launcher:
    """In the place of `remote.launch`."""
    one = threading.Lock()

    def __init__(self, setup, options: dict):
        self.setup, self.options, self.run = setup, options, None
        self.over = threading.Event()               # the next scene has begun: nobody waits for this password any more

    def __call__(self, kind, user, answers, front, staging, purge, sock=""):
        self.over.wait(self.options.get("ask", 0))
        if why := self.options.pop("refuses", ""):              # once; then the password was right
            raise remote.Refused(getattr(remote, why))
        with Launcher.one:
            if self.over.is_set():                  # a run of the scene before would answer for this one
                raise remote.Refused("The scene is over.")
            self.run = self.make(kind, answers, front, staging, purge)
        return Kept(self.run)

    def leave(self) -> None:
        with Launcher.one:
            self.over.set()

    def make(self, kind, answers, front=None, staging=False, purge=False) -> Run:
        found = self.setup.facts
        if kind in ("resume", "check"):
            todo = [] if kind == "check" else [SimpleNamespace(say=one) for one in SAYS]
            kind = (found.get("run") or {}).get("kind") or kind
        else:
            told = answers | {"front": front or {}, "staging": staging, "purge": purge}
            todo = plan.plan(kind, told, found | {"release_root": str(self.setup.release.root), "kept_full": None},
                             self.setup.release)
        run = Run(kind, SimpleNamespace(log=log()), found, answers, todo, ticket="window")
        run.lasts, run.reason = self.options.get("lasts", 600), self.options.get("reason", FAILED)
        run.back = self.options.get("put_back", True)     # False: not all of it came back
        run.broke, run.twice = self.options.get("broke"), self.options.get("twice", False)
        run.takes_over()
        Tried.table = TABLES.get(self.options.get("tests", "works"), {})
        Tried.form = "bot" if isinstance(answers.get("server"), dict) and answers["server"].get("no_address") else "app"
        Tried.staging, Tried.names = staging, self.options.get("names", [])
        Tried.login = (answers.get("login") or {}).get("how") in ("new", "join")
        Tried.joining = self.options.get("joining")
        Tried.phones, Tried.host = self.options.get("phones", []), (front or {}).get("host") or Tried.host
        Tried.slow = threading.Event() if self.options.get("tests") == "running" else None
        verify.make = Tried
        if not todo:
            run.end_run(True, "")
        elif answers.get("back") or (found.get("run") or {}).get("direction") == "back":
            run.say(found["run"]["step"], "back", "")          # [Put everything back]: `do back` ends it as run.resume does
        else:
            run.go(min(self.options.get("at", 12), len(todo)), self.options.get("line", ""))
        return run


class Kept:
    """The window's end of the socket: `end` lets the run go instead of ending it."""

    def __init__(self, run: Run):
        self.run = run

    def __getattr__(self, name):
        return getattr(self.run, name)

    def secret(self, id: str, value: str) -> bool:      # as remote.Remote: with the window's ticket
        return self.run.secret(id, value, self.run.ticket)

    def end(self) -> None:
        self.run.closed.set()
