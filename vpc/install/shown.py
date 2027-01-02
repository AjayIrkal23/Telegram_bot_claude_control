"""What leaves the program towards the page and the terminal: questions without a secret, what was found on this PC,
and what is left for him at the end. No token, line, key, PIN or password leaves through here."""
from dataclasses import asdict

HIDDEN = {"set": True}
SESSIONS = {"x11": "X11", "wayland": "Wayland"}


def mask(id: str, value):
    """A secret that came in never goes out again, also not as the value of a question."""
    if value in (None, ""):
        return value
    if id in ("invite", "pin"):
        return HIDDEN
    if id == "server":
        return HIDDEN if isinstance(value, str) else value
    if id == "bot" and isinstance(value, dict) and value.get("token"):
        return HIDDEN
    if id == "login" and isinstance(value, dict) and value.get("password"):
        return value | {"password": HIDDEN}
    return value


def unmask(id: str, value, stored):
    """The page sends `{"set": true}` back where it has no value; the one that was given stands for it."""
    if value == HIDDEN:
        return stored
    if id == "login" and isinstance(value, dict) and value.get("password") == HIDDEN:
        return value | {"password": (stored or {}).get("password", "")}
    return value


def question(one, value) -> dict:
    out = asdict(one) | {"choices": list(one.choices)}
    if value is not None:
        out["value"] = mask(one.id, value)
    return out


def found_line(facts: dict) -> str:
    session = SESSIONS.get(facts.get("session"), "")
    desktop = {"gnome": f"GNOME on {session}" if session else "GNOME", "none": "no desktop",
               "other": "another desktop"}.get(facts.get("desktop"), "")
    system = f"Ubuntu {facts['ubuntu']}" if facts.get("ubuntu") else facts.get("system", "")
    return " · ".join(part for part in (system, desktop, f"user {facts.get('user', '')}") if part)


def facts(found: dict, refused: str | None, names: list[str]) -> dict:
    """What the page may know about this PC."""
    keys = ("user", "hostname", "desktop", "session", "chrome", "others", "kept", "run", "bot_says", "packages")
    return {key: found.get(key) for key in keys} | {
        "line": found_line(found), "refused": refused, "claude": bool(found.get("claude")), "gh": bool(found.get("gh")),
        "names": names, "keeps": "Your bot already runs on this PC. Its token, folders and Claude sessions are kept."
        if found.get("bot") and found.get("bot_says") and not found.get("installed") else None}


def left(found: dict, answers: dict, app: bool, fresh_bot: bool, kind: str) -> list[dict]:
    """"What is left for you", only what applies; {"text", "copy"?}."""
    out = []
    if app and not (answers.get("pin") or (found.get("kept") or {}).get("pin")) and kind in ("new", "change:address"):
        out.append({"text": "Set your PIN, in the app or here with: sudo vpc pin."})
    # only Wayland has an extension that a new session loads
    if app and found.get("desktop") == "gnome" and found.get("session") == "wayland" \
            and kind in ("new", "update", "repair", "back"):
        out.append({"text": "Sign out and in once at this PC: the pages Windows and Clipboard start then."})
    if fresh_bot:
        out.append({"text": "In BotFather: /setjoingroups, Disable."})
    if not found.get("claude"):
        out.append({"text": "Claude is not installed on this PC. In a terminal: curl -fsSL https://claude.ai/install.sh "
                            "| bash, then claude once to sign in.",
                    "copy": "curl -fsSL https://claude.ai/install.sh | bash"})
    if not found.get("gh"):
        out.append({"text": "For GitHub: sudo apt install gh.", "copy": "sudo apt install gh"})
    return out
