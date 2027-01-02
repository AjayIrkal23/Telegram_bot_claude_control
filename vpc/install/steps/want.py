"""What this PC is to be after the run: the answers, over those of before (`facts.answers`), over the defaults."""
from dataclasses import dataclass, field

from ..do import Do

VENV = ".local/share/vpc/venv"
BOTENV = ".config/claude-rc-bot/bot.env"
# folders in his home that a setup may have to make, deepest first: a removal takes again those that were not there
OWN_FOLDERS = (".config/claude-rc-bot", ".config/systemd/user", ".config/systemd",
               ".local/share/gnome-shell/extensions")      # only Wayland puts an extension there
CHANGES = ("change:name", "change:address", "change:server", "change:join", "change:bot", "change:shared")
UPDATES = ("update", "repair", "back")


@dataclass(frozen=True)
class Want:
    kind: str
    user: str
    uid: int
    group: str
    home: str
    build: str
    rel: str                       # where the release of this run lies for all steps after the first
    app: bool
    name: str
    host: str
    server: dict = field(default_factory=dict)          # domain, addr, cert_sha256, join
    key: str = ""                  # the front key that was made at the first check of the address
    token: str = ""                # a new token; "" keeps the one that a file holds
    owner: int | None = None
    folders: list = field(default_factory=list)
    pin: str | None = None
    login: dict = field(default_factory=dict)
    invite: str = ""
    others_use_it: bool = True
    shared: bool = False
    switches: dict = field(default_factory=dict)
    staging: bool = False
    bot_username: str = ""          # of the bot as it is after the run, for page.json and the last page

    @property
    def botenv(self) -> str:
        return f"{self.home}/{BOTENV}"

    @property
    def venv(self) -> str:
        return f"{self.home}/{VENV}"

    @property
    def updating(self) -> bool:
        return self.kind in UPDATES

    @property
    def changing(self) -> bool:
        return self.kind in CHANGES

    @property
    def copies(self) -> bool:
        """The run puts the files of its own build in; every other kind leaves /opt/vpc as it is."""
        return self.updating or self.kind in ("new", "change:address")

    @property
    def fresh(self) -> bool:
        """What is answered replaces what a file holds: a new setup, or a new address."""
        return self.kind in ("new", "change:address")


def put(path: str, root: bool = True, tree: bool = False) -> tuple:
    """The way back of a step that changes this file: as it was before the run."""
    args = {"path": path, "tree": True} if tree else {"path": path}
    return (Do(f"Putting back {path}", root=root, call="put_back", args=args),)


def emptied(home: str, folders: list, below: str = "") -> tuple:
    """The folders that a setup had to make go again, only when empty: what lies beside bot.env or the unit is his."""
    return tuple(Do(f"Removing {home}/{one} if it is empty", call="gone", args={"path": f"{home}/{one}", "empty": True})
                 for one in OWN_FOLDERS if one in folders and one.startswith(below))


def _line(text: str) -> dict:
    """An invitation that has ended is still read: a run that was broken off plans with it, and whoever takes one checks
    the time itself."""
    from .. import line
    return line.read(text, now=0) if text else {}


def want(answers: dict, facts: dict, release) -> Want:
    kind = facts["kind"]
    told = {**(facts.get("answers") or {}), **answers}
    installed = facts.get("installed") or {}
    server = told.get("server")
    invited = _line(told.get("invite") or "") if kind in ("new", "change:address", "change:join") else {}
    line = _line(server) if isinstance(server, str) else {}
    line = line or invited
    kept = (facts.get("kept_full") or {}) if server == {"kept": True} else {}
    no_address = isinstance(server, dict) and bool(server.get("no_address"))
    app = not no_address and bool(line or kept or installed.get("form") == "app")
    front = answers.get("front") or {}
    pc = line.get("pc") or {}
    host = (front.get("host") or pc.get("host") or kept.get("host") or installed.get("host") or "") if app else ""
    before = kept.get("server") or {}
    servers = {"domain": line.get("domain") or before.get("domain"),
               "addr": (line.get("front") or {}).get("addr") or before.get("addr"),
               "cert_sha256": (line.get("front") or {}).get("cert_sha256") or before.get("cert_sha256"),
               "join": line.get("join") or before.get("join")}
    shared = told.get("shared") or {"who": "no"}
    others = shared.get("who", "no") != "no"
    bot = answers.get("bot") or {}
    token = bot.get("token") or (_line(told.get("invite") or "").get("bot") if bot.get("same") else "") or ""
    owner = told.get("owner")
    owner = owner.get("id") if isinstance(owner, dict) else owner
    home = facts["home"]
    build = release.build
    return Want(
        kind=kind, user=facts["user"], uid=facts["uid"], group=facts.get("group") or facts["user"], home=home,
        build=build, rel="/opt/vpc.before" if kind == "back" else f"/var/lib/vpc-setup/release-{build}", app=app,
        name=told.get("name") or installed.get("name") or "", host=host,
        server={key: value for key, value in servers.items() if value}, key=front.get("key") or
        kept.get("front_key") or pc.get("key") or "", token=token, owner=owner,
        folders=list(told.get("folders") or [home]), pin=answers.get("pin"), login=told.get("login") or
        {"how": "later"}, invite=told.get("invite") or "", others_use_it=bool(told.get("from_shared", True)),
        shared=others,
        switches={"screen_view_first": bool(others and shared.get("view_first", True)),
                  "screen_notice": bool(others and shared.get("notice", True)),
                  "updates": shared.get("updates", "list_only") if others else "allow"},
        staging=kind != "golive" and bool(answers.get("staging") or installed.get("staging")),
        bot_username=told.get("bot_username") or "")
