"""What a PC that is set up offers, and what a removal takes away (adding-a-pc.md 4 and 5). It reads a few files that
his user may read and asks systemd about the old bot; it changes nothing."""
import json
import re
import subprocess
import time
from pathlib import Path

from . import botcheck, offlist
from .releasefile import Release, where
from .steps.bot import NAME, OTHERS, STARTS, UNIT, first_was, old_bot
from .steps.switched import bot_left, in_place, off
from .steps.want import VENV

OPT = "opt/vpc"


def _build(build) -> tuple:
    return tuple(int(part) for part in re.findall(r"\d+", str(build or "")))


def _read(path: Path) -> dict:
    try:
        found = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _needs_repair(found: dict, root: Path) -> bool:
    """Ubuntu got another Python since the programs were put together, or a file of ours is gone."""
    try:
        made = (root / found["home"].lstrip("/") / VENV / "pyvenv.cfg").read_text("utf-8")
    except (OSError, UnicodeError):
        made = ""
    version = re.search(r"^version *= *(\d+\.\d+)", made, re.MULTILINE)
    if version and found.get("python") and version[1] != found["python"]:
        return True
    files = _read(root / OPT / "release.json").get("files") or {}
    return any(not where(root / OPT, rel).exists() for rel in files)


def _others(found: dict) -> list[str]:
    return [str(peer.get("name")) for peer in (found.get("peers") or {}).values() if peer.get("name")]


def title(found: dict) -> str:
    """The line above the rows."""
    installed = found["installed"]
    address = f"with an address ({installed['host']})" if installed.get("host") else "bot only"
    since = f" · set up on {time.strftime('%d %B', time.localtime(installed['at']))}" if installed.get("at") else ""
    return f"{installed.get('name') or 'This PC'} · version {installed.get('build')} · {address}{since}"


def menu(found: dict, release: Release, root: Path = Path("/")) -> list[dict]:
    """[{"what", "title", "text", "button"?}]; only what can be done now."""
    installed, rows = found["installed"], []

    def row(what: str, name: str, text: str = "", button: str = "") -> None:
        rows.append({"what": what, "title": name, "text": text} | ({"button": button} if button else {}))

    app = installed.get("form") == "app"
    # a repair writes a new `at`, which puts the PC on the list again; the bot of before would not read it
    off = offlist.taken_off(found) and not installed.get("bot_back") and not installed.get("staging")
    if off:
        row("repair", "Bring this PC back", "It was taken off the list of your bot.", "Bring back")
    if _build(release.build) > _build(installed.get("build")):
        new = (release.changes or [{}])[0].get("what") or []
        row("update", f"Update to {release.build}", " ".join(map(str, new)), "Update")
    row("change:name", "Name", str(installed.get("name") or ""))
    row("change:address", "Address", installed.get("host") if app else "None yet: only the bot works.")
    if app:
        row("change:server", "Server", "A new line of the same server, after its join secret or certificate changed.")
        if not _others(found):
            row("change:join", "Join your other PCs", "With an invitation that one of them makes.")
    old = _others(found)
    row("change:bot", "Bot", f"Your other PCs still have the old token: {', '.join(old)}. Set it there too, in the "
                             "app under Your PCs." if old else "A new token, or another bot.")
    row("change:shared", "Who uses this PC", "The web login lives on this PC. On a shared PC it opens this PC only; "
                                             "sign-in for your others ends." if app and old else "")
    before = _read(root / "opt/vpc.before/release.json").get("build")
    if before and _build(before) < _build(installed.get("build")):
        row("back", f"Go back to {before}", "The version before, with its requirements.")
    if found.get("before_unit") and not installed.get("staging") and not installed.get("bot_back") \
            and not old_bot(found)[0]:
        row("bot-back", "Your old bot again", "Stops the bot of this program and starts the one of before. The app "
                                              "stays.")
    if installed.get("staging"):
        row("golive", "Make it public", "Takes the real certificate and the bot.")
    if _needs_repair(found, root) and not off:
        row("repair", "Repair", "Ubuntu was upgraded. The programs of Docketrun Assist are put together anew.")
    row("check", "Check everything")
    row("remove", "Remove")
    return rows


def which_bot(kind: str, found: dict) -> str:
    """The row "Bot" before --golive, --bot-back, --update and --remove: which bot stops and which one answers."""
    ours_stops = "The bot of this program stops."
    old = in_place(found)                   # his unit is where ours would be
    runs = old and (found.get("old_bot_now") or {"active": True})["active"]
    if kind == "bot-back":                  # he asks for it, so one that does not run now is started
        then = "Your old bot goes on answering." if runs else "Your old bot answers afterwards."
        return then if old else f"{ours_stops} {then}"
    his = "Your old bot goes on answering." if runs else "Your old bot stays off, as now."
    if kind == "remove":
        if old:
            return his
        if not found.get("before_unit"):
            return f"{ours_stops} No bot answers on this PC afterwards."
        why, back = old_bot(found)
        then = "stays off: another PC uses this bot" if why == OTHERS else \
            "answers afterwards" if "start" in back else \
            "does not run afterwards; it starts again with the PC" if back else "stays off, as before"
        return f"{ours_stops} Your old bot {then}."
    installed = found.get("installed") or {}
    if kind == "update" and bot_left(kind, installed.get("staging"), found):
        return his if old else "No bot runs here: this PC is on the test certificate."
    if runs:
        return "Your old bot stops. The bot of this program answers afterwards."
    if kind == "update" and not old:
        ours = found.get("our_bot_now") or {"enabled": True, "active": True}
        if ours["active"]:
            return "The bot of this program starts anew and answers afterwards."
        if off(ours):
            return "The bot of this program is switched off and stays off."
        return "The bot of this program does not run now and is not started."
    return "The bot of this program starts and answers afterwards."


def removal(found: dict, purge: bool) -> dict:
    """The page before [Remove]: {"groups", "packages", "notes"}."""
    installed = found.get("installed") or {}
    goes = ["The services", "This PC in the chat"]
    if installed.get("host"):
        goes += [f"The app at {installed['host']}", "The web login, if it lives here"]
    stays = ["Your files and your projects", "Claude sessions that run now", "Ubuntu's settings"]
    kept = "the address, PIN, paired devices and the log"
    if purge:
        goes.append(f"{kept[0].upper()}{kept[1:]}, and the list of transfers")
    else:
        stays.append(f"For the next setup: {kept}")
        stays.append("Your other PCs keep it in their list as \"not installed at the moment\"")
    notes = []
    listed = [str(peer.get("name")) for peer in (found.get("peers") or {}).values() if peer.get("page") == "theirs"]
    if listed:
        notes.append(f"{listed[0]} lists your other PCs. Afterwards join them again: sudo vpc setup --change join at "
                     "one of them.")
    return {"groups": [{"title": "Goes away", "rows": goes, "change": ""},
                       {"title": "Stays", "rows": stays, "change": ""},
                       {"title": "Bot", "rows": [which_bot("remove", found)], "change": ""}],
            "packages": found.get("packages") or [], "notes": notes}


def bot_now(root: Path, run, sleep=time.sleep) -> dict:
    """claude-rc-bot after a removal, for the end line: whether his own unit is there, and what systemd does with it.
    Active means that the same process stays for a moment: a bot that dies after its start is up for a moment too."""
    def sh(argv: list):
        try:
            return run(argv, capture_output=True, text=True, errors="replace", timeout=10, check=False)
        except (OSError, subprocess.SubprocessError):
            return subprocess.CompletedProcess(argv, 1, "", "")

    try:
        unit = (root / UNIT.lstrip("/")).read_text("utf-8")
    except (OSError, UnicodeError):
        unit = ""
    return {"his": bool(unit) and "/opt/vpc" not in unit,
            "enabled": sh(["systemctl", "is-enabled", NAME]).stdout.strip() == "enabled",
            "active": botcheck.stays(sh, NAME, False, 5, sleep)["state"] == "works"}


def _old_bot_now(found: dict, now: dict, rows: list) -> str:
    why, back = old_bot(found)
    by_hand = "sudo systemctl enable --now claude-rc-bot."
    failed = {row.get("say"): str(row.get("line") or "").rstrip(".") for row in rows if row.get("state") == "failed"}
    for what, did_not in (("start", "did not start"), ("enable", "does not start with the PC")):
        if STARTS[what] in failed and not (what == "start" and now["active"]):
            return f"Your old bot {did_not}: {failed[STARTS[what]]}. To try again: {by_hand}"
    if now["active"]:     # `--bot-back` may have started one that did not run before the setup
        again = "start" in back and first_was(found)["active"]
        return "Your old bot runs again, as before." if again else "Your old bot runs."
    if why == OTHERS:
        return f"Your old bot stays off: it would take messages that belong to your other PCs. To start it anyway: {by_hand}"
    if why and not now["enabled"]:
        return "Your old bot stays off, as before."
    if now["enabled"] and back == ("enable",):
        return f"Your old bot does not run now. It starts again with the PC. To start it now: {by_hand}"
    return f"Your old bot does not run. To start it: {by_hand}"


def removed(found: dict, now: dict, rows: list = ()) -> str:
    """The line after it, about the bot (adding-a-pc.md 5): what is there, not what should be. `now`: `bot_now`.
    `rows`: the run as it ended, for a start that failed."""
    name = (found.get("installed") or {}).get("name") or "this PC"
    if found.get("before_unit") or now["his"]:      # the setup may not know any more that it kept his unit
        bot = _old_bot_now(found, now, rows)
    else:
        bot = "The bot does not run on this PC any more."
        if not found.get("others_on_bot"):
            bot += " The menu button of the bot is Telegram's own again."
    return f"Docketrun Assist is removed from {name}. {bot}"
