"""What the root part settles before the first step (contracts 28.2): the facts only root can read, the answers that
[Go on] needs, the version that the run is done with, and the plan, checked against calls.py."""
import grp
import json
import os
from pathlib import Path

from . import calls, plan, state
from .aptcalls import there
from .ctx import Ctx
from .do import LATER
from .facts_bot import unit_state

RUNFILE = "run.json"


class Refused(Exception):
    pass


def _json(path: Path) -> dict:
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def gather(ctx: Ctx, program: Path) -> dict:
    """facts.py, and what only root can read."""
    from . import facts as looked
    os.environ["SUDO_USER"] = ctx.user
    found = dict(looked.facts(ctx.root))
    found |= {"user": ctx.user, "uid": ctx.uid, "home": ctx.home, "group": grp.getgrgid(ctx.gid).gr_name}
    setup = _json(ctx.path("/etc/vpc/setup.json"))
    if found.get("installed"):
        noted = ("staging", "linger_was", "folders_missing", "settings_mode", "bot_back", "old_bot_was")
        found["installed"] = found["installed"] | {key: setup.get(key) for key in noted}
    # A lost or damaged list is not an empty one: then what facts.py read from pcs.json stands, or the page files would
    # be made with this PC alone and every browser would forget the others (27.1).
    try:
        found["peers"] = json.loads(ctx.path("/var/lib/vpc/peers.json").read_text("utf-8"))
    except (OSError, ValueError):
        pass
    found["face_guard"] = ctx.path("/etc/systemd/system/face-guard.service").is_file()
    found["before_unit"] = (state.folder(ctx.root) / "before" / "claude-rc-bot.service").is_file()
    aside = ctx.path(f"{ctx.home}/docketrun-assist-acme")          # certificates that a purge put there (28.6)
    found["acme"] = sorted(one.name for one in aside.iterdir()) if aside.is_dir() and not aside.is_symlink() else []
    found["registered"] = there(ctx, "docketrun-assist")
    try:
        found["release_root"] = "/" + str(program.relative_to(Path(ctx.root).resolve()))
    except ValueError:
        found["release_root"] = str(program)
    return found


def hide(ctx: Ctx, msg: dict) -> None:
    answers = msg.get("answers") or {}
    for one in (answers.get("pin"), (answers.get("bot") or {}).get("token"), answers.get("invite"),
                (answers.get("login") or {}).get("password"), answers.get("server"),
                (msg.get("front") or {}).get("key"), msg.get("ticket")):
        ctx.log.hide(one if isinstance(one, str) else "")


def keep_answers(ctx: Ctx, msg: dict) -> None:
    """run.json: what [Go on] needs after a power cut. Never the PIN and never the web password."""
    answers = dict(msg.get("answers") or {})
    if answers.get("pin"):
        answers["pin"] = LATER + "pin"
    if (answers.get("login") or {}).get("password"):
        answers["login"] = answers["login"] | {"password": LATER + "password"}
    kept = {key: msg[key] for key in ("kind", "user", "front", "staging", "purge") if key in msg}
    folder = state.folder(ctx.root)
    folder.mkdir(parents=True, exist_ok=True, mode=0o755)
    from . import fileops
    fileops.write(folder / RUNFILE, json.dumps(kept | {"answers": answers}).encode(), 0o600)


def _began(ctx: Ctx, build: str, found):
    """[Go on] is done with the version that the run began with, whichever program asks: the one in /opt/vpc may be the
    old one again, and after `--back` .before holds the newer one."""
    staged = state.folder(ctx.root) / f"release-{build}"
    for place in (staged, ctx.path("/opt/vpc.before"), ctx.path("/opt/vpc")):
        if _json(place / "release.json").get("build") == build:
            return plan.release(place)
    if found.build != build:
        raise Refused(f"Go on with the file that the setup began with, version {build}.")
    return found


def prepare(ctx: Ctx, msg: dict, program: Path) -> tuple:
    """(kind, facts, answers, steps). The plan is checked against calls.py before anything is done."""
    kind, facts, resumed = msg["kind"], None, msg["kind"] == "resume"
    if resumed:
        open_, kept = ctx.journal.read(), _json(state.folder(ctx.root) / RUNFILE)
        if not open_ or not kept:
            raise Refused("There is no setup to go on with.")
        asked = msg.get("answers") or {}
        kind, facts, msg = open_["kind"], open_["facts"], kept
        # a boot since the cut may have started the bot that the run found off: the end line must not say it does not run
        facts = facts | {"bot_runs_now": unit_state(
            lambda word: ctx.sh(["systemctl", f"is-{word}", "claude-rc-bot"], check=False).stdout.strip())["active"]}
        if asked.get("from_apt"):                   # apt is the one that removes now, so the plan must not ask it to
            msg = kept | {"answers": (kept.get("answers") or {}) | {"from_apt": True}}
        hide(ctx, msg)
    elif run := ctx.journal.read():
        raise Refused(state.broken(run))
    else:
        ctx.forget_undo()                           # nothing of an earlier run is used on this one's way back
    facts = facts or gather(ctx, program)
    facts["kept_full"] = state.kept(ctx.root)
    before = facts["kept_full"] or {}
    ctx.log.hide([before.get("front_key"), before.get("root_key"), (before.get("server") or {}).get("join")])
    answers = dict(msg.get("answers") or {}, front=msg.get("front"), staging=msg.get("staging", False),
                   purge=msg.get("purge", False))
    source = program
    if kind == "back":
        source = ctx.path("/opt/vpc.before")
        if not (source / "release.json").is_file():          # else `--back` says that a file is damaged
            raise Refused("There is no version before this one to go back to.")
        facts["release_root"] = "/opt/vpc.before"
    release = plan.release(source)
    if resumed and facts.get("build"):
        release = _began(ctx, facts["build"], release)
    else:
        facts["build"] = release.build
    installed = _json(ctx.path("/opt/vpc/release.json"))
    # .before could not tell two such versions apart; a removal copies none, and has to work whatever lies there
    if kind not in ("remove", "bot-back") and installed.get("build") == release.build \
            and installed.get("files") != release.files:
        raise Refused("Write what is new into vpc/changes.json first.")
    todo = plan.plan(kind, answers, facts, release)
    for one in todo:
        calls.check(one, ctx.home)
    ctx.note("facts", {key: value for key, value in facts.items() if key != "kept_full"})
    return kind, facts, answers, todo
