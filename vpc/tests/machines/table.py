"""The rows of the one table and its rules (test-machines.md 3 to 7). Rows are read from the code; the rows of what only
the page does, of the setup and of the disasters are typed here, never taken from the cases that happen to exist."""
import argparse
import ast
import hashlib
import pkgutil
import re
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path
from unittest.mock import patch

from vpc.tests.machines import names

REPO = Path(__file__).resolve().parents[3]
MACHINE = tuple(c for c in names.COLUMNS if c not in names.REAL and c != "joined")
BOTH = ("22.04-x11", "26.04-wayland")          # where a disaster without ● is tried
RESULTS = ("works", "fails", "not here")

PAGE_ROWS = """screen.edge screen.panel term.tabs term.split term.find term.prompts term.keys term.commands
term.paths term.claude code.open code.write code.find code.tabs code.tree code.search code.git code.diff code.changed
code.draft code.beside login set first_control notme pass search home switch install update offline line.slow
line.cut""".split()
SETUP_ROWS = """page text deb sh shared old_bot bot_fails bot_back back bot_only add_address change.name change.address
change.server change.join change.bot change.shared golive repair resume update apt_remove apt_purge apt_upgrade
girni_way girni_cut_on girni_cut_back""".split()
JOINED_ROWS = ["join", *(f"join.{n}" for n in "off again slow lock token files forget bots".split()),
               "bot.move", "bot.takeover", "bot.once"]
# name: "●" on every column, "" on 22.04 X11 and 26.04 Wayland, "soak" there and only with --soak
DISASTERS = {
    "power_cut": "●", "change_not_kept": "●", "change_not_kept_killed": "●", "change_not_kept_power": "",
    "network_away": "", "firewall": "", "disk_full": "●", "clock_jumps": "", "clock_years": "", "setup_killed": "soak",
    "setup_power_cut": "", "setup_closed": "", "server_away": "", "server_away_long": "soak", "update": "●",
    "removal": "●", "setup_troubles": "●", "services_killed": "", "no_memory": "", "suspend": "", "apt_upgrade": "",
    "two_devices": "",
}
# what only real things can show (section 6): such a row may be "not here" in every machine
ONLY_REAL = {
    "guard.*": "Face Guard and its camera", "page.guard": "Face Guard and its camera", "topic.guard": "Face Guard",
    "cam.*": "a camera", "page.cameras": "a camera", "topic.cameras": "a camera", "setting.camera": "a camera",
    "net.warp": "Cloudflare WARP's account", "pkg.firmware.update": "firmware",
    "pkg.snap.*": "programs that a snap store has to deliver", "power.wake": "a computer that is really off",
}
EVERY = ["vpc/__init__.py", "vpc/common/**", "vpc/root/*.py", "vpc/root/auth/**", "install/**", "systemd/**",
         "requirements-*"]                      # core, setup and units belong to every area
_AGENT = ["vpc/agent/*.py", "door/**"]
_DESK = ["vpc/agent/desktop/**", "vpc/agent/areas/desktop.py", "vpc/agent/areas/settings*.py", "vpc/extension/**"]
_SYSTEM = ["vpc/agent/system/**", "vpc/agent/areas/system.py", "vpc/root/verbs/**", "vpc/root/job*.py"]
_NET = ["vpc/agent/network/**", "vpc/agent/areas/network.py", "vpc/root/verbs/**"]
_PARTS = {
    "net speed bt": _NET, "apps display sound media windows clip color settings setting notify": _DESK,
    "svc proc pkg pm2 container user drive print sys power change job": _SYSTEM,
    "files rfiles transfers": ["vpc/agent/files/**", "vpc/agent/areas/files.py", "vpc/agent/transfer*.py",
                               "vpc/agent/areas/transfers.py"],
    "term": ["vpc/agent/term/**", "vpc/agent/areas/terminal.py"],
    "claude github": ["vpc/agent/claude/**", "vpc/agent/areas/claude.py", "*.py"],
    "code": ["vpc/agent/code/**", "vpc/agent/areas/code.py"],
    "screen": ["vpc/screen/**", "vpc/agent/areas/screen.py"], "talk": ["vpc/talk/**", "vpc/agent/areas/talk.py"],
    "auth vpc push devices guard cam": ["vpc/agent/areas/core.py", "vpc/agent/push/**", "vpc/root/**"],
    "chat cmd bot": ["*.py", "vpc/agent/chat*.py"],
}


@dataclass(frozen=True)
class Row:
    id: str
    area: str
    columns: tuple = MACHINE
    soak: bool = False


def vpc_commands() -> list[str]:
    """The commands of `vpc`, from its own parser."""
    from vpc.root import cli

    class Built(Exception):
        pass

    def stop(parser, *_args, **_kwargs):
        raise Built(parser)
    with patch.object(argparse.ArgumentParser, "parse_args", stop):
        try:
            cli.main([])
        except Built as built:
            actions = built.args[0]._actions
    return [name for action in actions if isinstance(action, argparse._SubParsersAction) for name in action.choices]


def chat_commands() -> list[str]:
    """The names in `COMMANDS` of the bot's menus, read without importing them: the venv of the app has no
    python-telegram-bot."""
    found = []
    for module in ("menu.py", "vpc_menu.py"):
        for node in ast.parse((REPO / module).read_text()).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "COMMANDS" for t in node.targets):
                found += [name for name, _ in ast.literal_eval(node.value)]
    return found


def rows() -> dict[str, Row]:
    from vpc.common import registry
    from vpc.agent.areas.settings_rows import ROWS
    from vpc.install import steps
    from vpc.root.push.subs import KINDS
    out: dict[str, Row] = {}

    def add(row_id: str, area: str, columns: tuple = MACHINE, soak: bool = False) -> None:
        out.setdefault(row_id, Row(row_id, area, columns, soak))

    for action in registry.load():
        add(action, action.split(".")[0])
    for topic in registry.TOPICS:
        add(f"topic.{topic}", "topic")
    for kind in KINDS:                                      # contracts 19.1
        add(f"notify.{kind}", "notify")
    for row in ROWS:
        add(f"setting.{row.id}", "setting")
    for family in ("shortcuts.*", "color.<n>", "color.<n>.on", "app.<child>.*"):      # made while the code runs
        add(f"setting.{family}", "setting")
    for page in registry.PAGES:
        add(f"page.{page}", "page")
    for name in PAGE_ROWS:
        add(f"page.{name}", "page")
    for name in vpc_commands():
        add(f"cmd.vpc.{name}", "cmd")
    for name in chat_commands():
        add(f"cmd.chat.{name}", "cmd")
    for part in pkgutil.iter_modules(steps.__path__):
        if part.name not in ("want", "page"):               # their helpers, no part of a run
            add(f"install.{part.name}", "setup")
    for name in SETUP_ROWS:
        add(f"setup.{name}", "setup")
    for name in JOINED_ROWS:
        add(name, "join", ("joined",))
    for name, mark in DISASTERS.items():
        add(f"disaster.{name}", "disaster", MACHINE if mark == "●" else BOTH, mark == "soak")
    return out


def only_real(row_id: str) -> str | None:
    return next((why for pattern, why in ONLY_REAL.items() if fnmatch(row_id, pattern)), None)


def area_patterns(area: str) -> list[str]:
    """The files of opt/ that the cells of this area rest on."""
    for areas, patterns in _PARTS.items():
        if area in areas.split():
            return EVERY + _AGENT + patterns
    return ["**"]                       # a page, topic, disaster or setup row belongs to every part that it shows


def _matches(path: str, pattern: str) -> bool:
    """`*` stays in one folder and `**` goes through all of them; fnmatch alone lets `*` go through."""
    wild = {"**": ".*", "*": "[^/]*"}
    return re.fullmatch("".join(wild.get(part, re.escape(part)) for part in re.split(r"(\*\*|\*)", pattern)),
                        path) is not None


def area_sum(files: dict[str, str], area: str) -> str:
    """Over the files of release.json that this area rests on: a cell holds for a newer release while it is the same."""
    patterns = area_patterns(area)
    total = hashlib.sha256()
    for path, sha in sorted(files.items()):
        if any(_matches(path, pattern) for pattern in patterns):
            total.update(f"{path}\0{sha}\n".encode())
    return total.hexdigest()[:16]


def current(cell: dict | None, area: str, files: dict[str, str] | None) -> bool:
    return bool(cell) and (files is None or cell.get("sum") in (None, area_sum(files, area)))


def check(table: dict[str, Row], cases: dict, results: dict[str, dict] | None = None, out: Path | None = None,
          files: dict[str, str] | None = None, soak: bool = False) -> list[str]:
    """Every mistake, one line each. `results`: column -> row -> cell; without it only the cases are looked at.
    `files`: path -> sha256 of the release in hand. `out`: where the evidence lies."""
    wrong = [f"a case for a row that does not exist: {row}" for row in sorted(set(cases) - set(table))]
    wrong += [f"no case: {row}" for row in sorted(set(table) - set(cases))]
    if results is None:
        return wrong
    for column, cells in results.items():
        for row_id, row in table.items():
            if column in names.REAL or column not in row.columns or row_id not in cases:
                continue
            cell = cells.get(row_id)
            if row.soak and not soak and cell is None:
                wrong.append(f"{column}: {row_id} takes long and was left out (--soak)")
            elif not current(cell, row.area, files):
                wrong.append(f"{column}: {row_id} has no result for this build")
        for row_id, cell in cells.items():
            result = cell.get("result")
            if result not in RESULTS:
                wrong.append(f"{column}: {row_id} has no result")
            elif result == "fails":
                wrong.append(f"{column}: {row_id} fails: {cell.get('why', '')}".rstrip(": "))
            elif result == "not here" and not str(cell.get("why", "")).strip():
                wrong.append(f"{column}: {row_id} is 'not here' without a reason")
            elif result == "works" and out and not any((out / column / row_id).glob("*")):
                wrong.append(f"{column}: {row_id} works without evidence")
    for row_id, row in table.items():
        cells = [results[c].get(row_id) for c in row.columns if c in results and c not in names.REAL]
        columns = [c for c in row.columns if c in names.BUILT or c == "joined"]
        if not cells or len(cells) < len(columns) or only_real(row_id):
            continue
        whys = {(cell or {}).get("why") for cell in cells if (cell or {}).get("result") == "not here"}
        if len(whys) == 1 and all((cell or {}).get("result") == "not here" for cell in cells):
            wrong.append(f"{row_id} is 'not here' in every machine ({whys.pop()}), and section 6 does not name it")
    return wrong
