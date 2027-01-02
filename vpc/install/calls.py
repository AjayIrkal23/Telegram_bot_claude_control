"""The names that a step may call (contracts 30.4), their arguments, and where each may write. The root part checks
every step against this before it acts, so that nothing of a run can be used for something else."""
import posixpath

from .do import Do

ROOT = {
    "folder": ("path", "mode", "owner"), "tree": ("from", "to", "owner", "keep_assets?"),
    "swap": ("path", "with?"), "swap_back": ("path", "with?"), "state": ("set",), "kept": (),
    "deb": ("from", "to"), "stage": ("from",), "boot_mark": ("at", "pairs?"), "unit": ("name", "text"),
    "unit_off": ("name",), "service": ("name", "do", "ours?", "settle?"), "apt": ("names", "optional?"),
    "apt_gone": ("names", "run?"), "apt_own": (), "purge": (), "keep": ("path",),
    "put_back": ("path", "from?", "tree?"), "tell": ("text",),
    "settings": ("path", "mode", "set", "add", "from?", "only?", "drop?", "also?", "bot_id_from?", "copy?"),
    "pin": ("pin?",), "admin": ("cmd", "args"), "linger": ("on",), "gone": ("path", "empty?"), "releases_gone": (),
}
USER = {
    "folder": ("path", "mode", "owner"), "tree": ("from", "to", "owner"), "swap": ("path", "with?"),
    "swap_back": ("path", "with?"),
    "settings": ("path", "mode", "set", "add", "from?", "only?", "drop?", "also?", "claude_from?"),
    "gone": ("path", "empty?"), "venv": ("path", "requirements"), "user_unit": ("name", "text"),
    "user_service": ("name", "do"), "extension": ("name", "on", "from?"), "dress": ("host?", "off?"),
    "board": ("on",), "note": ("key", "value"), "check": ("id", "seconds", "when?", "fatal?", "build?"),
    "put_back": ("path", "from?", "tree?"),
}
# What the root part may write, and what the user's steps may write. {home} is the user's home folder.
ROOT_BELOW = (
    "/opt/vpc", "/opt/vpc.new", "/opt/vpc.before", "/etc/vpc", "/var/lib/vpc", "/var/lib/vpc-setup", "/var/log/vpc",
    "/usr/local/bin/vpc", "/usr/local/lib/vpc-setup-boot", "/etc/systemd/system/vpc-root.service",
    "/etc/systemd/system/claude-rc-bot.service", "/etc/systemd/system/vpc-setup-boot.service",
    "{home}/.config/claude-rc-bot/pin.json", "{home}/.local/state/vpc", "{home}/.local/state/claude-rc-bot",
    "{home}/docketrun-assist-acme",
)
USER_BELOW = (
    "{home}/.config/vpc", "{home}/.config/claude-rc-bot", "{home}/.config/systemd/user/vpc-agent.service",
    "{home}/.local/share/vpc", "{home}/.local/state/vpc", "{home}/.local/state/claude-rc-bot",
    "{home}/.cache/docketrun-assist", "{home}/docketrun-assist-setup.html",
    "{home}/.local/share/gnome-shell/extensions/virtual-pc@docketrun",
)
EMPTY_BELOW = ("{home}/.config/systemd",    # made for our unit: a user may take such a folder only when it is empty
               "{home}/.local/share/gnome-shell/extensions")
UNITS = ("vpc-root.service", "claude-rc-bot.service", "vpc-setup-boot.service")
USER_UNITS = ("vpc-agent.service",)
_WRITES = {"folder": "path", "tree": "to", "swap": "path", "swap_back": "path", "settings": "path", "gone": "path",
           "put_back": "path", "deb": "to", "venv": "path"}


class Refused(Exception):
    pass


def below(path: str, roots: tuple, home: str) -> bool:
    if not isinstance(path, str) or not path.startswith("/") or posixpath.normpath(path) != path:
        return False
    for root in (one.replace("{home}", home) for one in roots):
        # venv.new, venv.before and /opt/vpc.new trade places with the folder they stand beside
        if path == root or path.startswith(root + "/") or path in (root + ".new", root + ".before", root + ".older"):
            return True
    return False


def writes(do: Do) -> str | None:
    """The path that this step changes, when it names one."""
    if do.write:
        return do.write[0]
    if do.call in _WRITES:
        return do.args.get(_WRITES[do.call])
    return None


def check(do: Do, home: str) -> None:
    """Raises Refused for a step that no run of ours makes."""
    if do.run and (do.root or do.call or do.write):
        raise Refused(f"{do.say}: only the user's steps run a program of their own")
    if do.call:
        table = ROOT if do.root else USER
        if do.call not in table:
            raise Refused(f"{do.say}: no call {do.call}")
        need = {name for name in table[do.call] if not name.endswith("?")}
        known = {name.rstrip("?") for name in table[do.call]}
        if not need <= set(do.args) <= known:
            raise Refused(f"{do.say}: the arguments of {do.call} are not right")
        if do.call in ("unit", "unit_off") and do.args["name"] not in UNITS + USER_UNITS:
            raise Refused(f"{do.say}: not a unit of ours")
        if do.call == "user_unit" and do.args["name"] not in USER_UNITS:
            raise Refused(f"{do.say}: not a unit of ours")
    path = writes(do)
    roots = ROOT_BELOW if do.root else USER_BELOW
    if do.call == "gone" and not do.root and do.args.get("empty"):
        roots += EMPTY_BELOW
    if path is not None and not below(path, roots, home):
        raise Refused(f"{do.say}: {path} is no folder of this setup")
    for one in (*do.back, *do.otherwise):
        check(one, home)
