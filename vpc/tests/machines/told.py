"""The files that the setup would have written on the test's PC, made by the setup's own functions (install.md 1, steps 5
to 7), so that a machine without the setup program reads the same as one with it."""
import json

from vpc.tests.machines import image
from vpc.tests.machines.machine import USER


def want(app: bool, build: str):
    """What the setup of the test's PC would have been told."""
    from vpc.install.steps.want import Want
    who = image.identity()
    server = {"domain": "machines.internal", "addr": "pc.machines.internal:443", "cert_sha256": who["cert_sha256"],
              "join": who["join"]}
    return Want(kind="new", user=USER, uid=1000, group=USER, home=f"/home/{USER}", build=build, rel="/opt/vpc",
                app=app, name=who["pc"], host=who["host"] if app else "", server=server if app else {},
                key=who["front_key"] if app else "", token=who["token"], owner=who["owner"],
                folders=[f"/home/{USER}/projects"])


def page_config(name: str, host: str, build: str) -> dict:
    """The config.json of a page that knows one PC, for a door that runs on this PC (fakes/localpc.py)."""
    pc = {"name": name, "host": host, "system": "linux", "shared": False, "letter": name[0].upper(),
          "shape": "circle", "place": "test machine"}
    return {"pc": name, "build": build, "bot": "testbot", "caa": False, "pcs": [pc]}


def settings(app: bool, release) -> dict:
    """path in the machine -> (text, mode, owner)."""
    from vpc.install.steps import files, page, settings as made, units
    w = want(app, release.build)
    facts = {"face_guard": False, "claude": f"/home/{USER}/.local/bin/claude", "answers": {}, "peers": {}}
    bot = {"PC_NAME": w.name, "PROJECTS_ROOT": ":".join(w.folders), "CLAUDE_CMD": made.CLAUDE.format(facts["claude"]),
           "GITHUB_SCOPES": "workflow", "FACE_GUARD_URL": "", "TELEGRAM_BOT_TOKEN": w.token,
           "ALLOWED_USER_IDS": str(w.owner)}
    out = {w.botenv: ("".join(f"{k}={v}\n" for k, v in bot.items()), 0o600, USER),
           "/etc/systemd/system/claude-rc-bot.service":
               (units.fill(release, "claude-rc-bot.service", w, facts), 0o644, "root"),
           "/usr/local/bin/vpc": (files.COMMAND, 0o755, "root")}
    if not app:
        return out
    agent = made.agent_config(w, facts)
    for path, text in page.contents(w, facts, release).items():
        out[path] = (text, 0o644, "root")
    root = made.root_config(w) | {"bot_ids": [int(w.token.split(":")[0])]}
    out["/etc/vpc/root.json"] = (json.dumps(root, indent=1), 0o600, "root")
    out["/etc/vpc/bot.env"] = (f"TELEGRAM_BOT_TOKEN={w.token}\n", 0o600, "root")
    out[f"{w.home}/.config/vpc/agent.json"] = (json.dumps(agent, indent=1), 0o600, USER)
    out["/etc/systemd/system/vpc-root.service"] = (units.fill(release, "vpc-root.service", w, facts), 0o644, "root")
    out[f"{w.home}/.config/systemd/user/vpc-agent.service"] = (
        units.fill(release, "vpc-agent.service", w, facts), 0o644, USER)
    return out
