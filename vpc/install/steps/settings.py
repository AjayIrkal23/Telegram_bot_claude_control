"""Settings (install.md 1, steps 5 and 6). A new setup and a new address write what was answered; every other run
adds only what a file does not have, so that an older version still reads them after a way back."""
from ..do import Do
from .page import page_files
from .want import put, want

ACME = "https://acme-v02.api.letsencrypt.org/directory"
ACME_STAGING = "https://acme-staging-v02.api.letsencrypt.org/directory"
CLAUDE = "{} remote-control --spawn same-dir --permission-mode bypassPermissions"


def _part(w, full: dict) -> dict:
    """What a change of this kind replaces."""
    keys = {"change:name": ("pc",), "change:shared": ("shared", "switches"), "change:server": ("server", "front")}
    part = {key: full[key] for key in keys.get(w.kind, ()) if key in full}
    if w.kind == "change:server" and "front" in part:
        part["front"] = {key: value for key, value in part["front"].items() if key != "key"}
    return part


def _json(w, say: str, path: str, full: dict, root: bool, **more) -> Do:
    args = {"path": path, "mode": 0o600, "set": full if w.fresh else _part(w, full), "add": full, **more}
    return Do(say, root=root, call="settings", args=args, secret=("set", "add"), back=put(path, root))


def agent_config(w, facts: dict) -> dict:
    return {
        "pc": w.name, "host": w.host, "shared": w.shared,
        "front": {"addr": w.server.get("addr"), "cert_sha256": w.server.get("cert_sha256"), "key": w.key,
                  "join": w.server.get("join")},
        "origins": [f"https://{w.host}"],
        "acme": {"email": "", "directory": ACME_STAGING if w.staging else ACME},
        "web_root": "/opt/vpc/web", "root_socket": "/run/vpc/root.sock", "projects_roots": w.folders,
        "wake": {}, "wake_mac": facts.get("wake"),
        "bot": {"env": w.botenv, "claude_cmd": CLAUDE.format(facts.get("claude") or "claude"),
                "github_scopes": "workflow"},
        "pcs": "/etc/vpc/pcs.json", "page": "/etc/vpc/page.json", "manifest": "/etc/vpc/manifest.webmanifest",
    }


def root_config(w) -> dict:
    full = {"pc": w.name, "host": w.host, "shared": w.shared, "user": w.user, "uid": w.uid,
            "origins": [f"https://{w.host}"], "switches": w.switches, "server": w.server}
    return full | ({"owner_ids": [w.owner]} if w.owner else {})


def bot_env(w, answers: dict, facts: dict) -> Do:
    """~/.config/claude-rc-bot/bot.env. Every key of an old .env is taken over, an empty one too, but not PCS."""
    add = {"PC_NAME": w.name, "PROJECTS_ROOT": ":".join(w.folders),
           "CLAUDE_CMD": CLAUDE.format(facts.get("claude") or "claude"), "GITHUB_SCOPES": "workflow"}
    if not facts.get("face_guard"):
        add["FACE_GUARD_URL"] = ""              # else one that does not answer in time holds the input
    set_ = {}
    if w.fresh or w.kind == "change:name":
        set_["PC_NAME"] = w.name
    if w.fresh and answers.get("folders"):
        set_["PROJECTS_ROOT"] = ":".join(w.folders)
    if w.token and (w.fresh or w.kind == "change:bot"):
        set_["TELEGRAM_BOT_TOKEN"] = w.token
    args = {"path": w.botenv, "mode": 0o600, "set": set_, "add": add}
    old = (facts.get("bot") or {}).get("env")
    if old and w.fresh:
        args |= {"from": old, "drop": ["PCS"]}
    if w.owner:
        args["also"] = {"ALLOWED_USER_IDS": str(w.owner)}
    return Do("Writing the settings of the bot", call="settings", args=args, secret=("set",),
              back=put(w.botenv, False))


def certificates_back(w, facts: dict) -> list[Do]:
    """`--purge` put them beside the home because a CAA entry names their account; the same address takes them back
    (28.6). Never with `--staging`, whose certificates `--golive` removes."""
    if w.staging or not {w.host, f"{w.host}+rsa"} & set(facts.get("acme") or ()):
        return []
    aside, ours = f"{w.home}/docketrun-assist-acme", f"{w.home}/.local/state/vpc"
    return [Do(f"Making {ours}", call="folder", args={"path": ours, "mode": 0o700, "owner": "user"},
               back=put(ours, False)),
            Do("Taking back the certificates of this address", call="tree",
               args={"from": aside, "to": f"{ours}/certs", "owner": "user"}, back=put(f"{ours}/certs", False, True)),
            Do(f"Removing {aside}", root=True, call="gone", args={"path": aside}, back=put(aside, True, True))]


def do(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    folders =[f"{w.home}/.config/claude-rc-bot"] + ([f"{w.home}/.config/vpc"] if w.app else [])
    todo = [Do(f"Making {path}", call="folder", args={"path": path, "mode": 0o700, "owner": "user"},
               back=put(path, False)) for path in folders]
    todo.append(bot_env(w, answers, facts))
    if not w.app:
        return todo
    todo += page_files(w, facts, release)
    todo.append(_json(w, "Writing the settings of the root service", "/etc/vpc/root.json", root_config(w), True,
                      bot_id_from=w.botenv))
    token = "/etc/vpc/bot.env"
    todo.append(Do("Giving the root service the token of the bot", root=True, call="settings", back=put(token),
                   args={"path": token, "mode": 0o600, "set": {}, "add": {}, "from": w.botenv,
                         "copy": ["TELEGRAM_BOT_TOKEN"]}))
    agent = f"{w.home}/.config/vpc/agent.json"
    todo.append(_json(w, "Writing the settings of the agent", agent, agent_config(w, facts), False,
                      claude_from=w.botenv))
    if w.fresh:
        front = f"{w.home}/.config/vpc/setup-front.json"
        todo.append(Do("Removing the note of the first check", call="gone", args={"path": front},
                       back=put(front, False)))
        todo.append(Do("Keeping the PIN" if w.pin is None else "Setting the PIN", root=True, call="pin",
                       args={"pin": w.pin}, secret=("pin",),
                       back=put("/var/lib/vpc/pin.json") + put(f"{w.home}/.config/claude-rc-bot/pin.json")))
        todo += certificates_back(w, facts)
    return todo
