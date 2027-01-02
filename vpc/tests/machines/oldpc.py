"""A machine like the PC that gets the app first: the old bot running from his folder beside what is none of ours. The
old bot comes out of git, never out of the folder that runs on this PC, and only with the owner's yes. And what the rows
with it ask of such a PC: who answers, and that the others run on."""
import os
import re
import subprocess
import time
from pathlib import Path

from vpc.tests.machines import case, flows, tree
from vpc.tests.machines.case import Held, chat, drawn, pause, sh, until
from vpc.tests.machines.flows import HOME
from vpc.tests.machines.machine import USER

LIVE_BOT = "36c217f"                # the commit of the bot that runs on girni today: the old bot of the tests
OLD = f"{HOME}/Documents/CODE_FILES/Telegram_bot_claude_control"
OURS = "/opt/vpc"                   # where the bot of the app runs
UNIT = "/etc/systemd/system/claude-rc-bot.service"
COLLEAGUE = "vpc-test-colleague"
# the colleague signed in, and a session of claude of his own that runs while the setup works: both end with a restart
SIGNED_IN = "systemd-run -q --unit=other-signed-in -p User=other -p PAMName=login /bin/sleep infinity"
SESSION = f"runuser -u {USER} -- env HOME={HOME} tmux -L claude-rc new-session -d -s rc-demo sleep infinity"
BOTS = ("for p in $(pgrep -f 'python[0-9.]* ([^ ]*/)?bot\\.py( |$)'); do echo \"$p $(readlink /proc/$p/cwd)\"; "
        "done; true")
# everything that is none of ours, to the process: a restart, a stop or a second start gives another text
OTHERS = f"""set -e
for unit in {COLLEAGUE} other-signed-in; do
    echo "$unit" $(systemctl show -p ActiveState -p MainPID -p ActiveEnterTimestampMonotonic "$unit")
done
docker inspect -f 'container {{{{.Name}}}} {{{{.State.Status}}}} {{{{.State.StartedAt}}}}' $(docker ps -aq)
runuser -u {USER} -- env HOME={HOME} pm2 jlist | tail -n 1 | python3 -c 'import json, sys
for one in json.load(sys.stdin):
    print("pm2", one["name"], one["pm2_env"]["status"], one["pid"], one["pm2_env"]["pm_uptime"])'
runuser -u {USER} -- env HOME={HOME} tmux -L claude-rc list-panes -a -F '#{{session_name}} #{{pane_pid}} #{{pane_dead}}' |
    while read -r name pid dead; do echo tmux "$name" "$pid" "$dead" $(ps -o lstart= -p "$pid"); done
"""
# else a look at them says nothing
RUNNING = (rf"^{COLLEAGUE} .*ActiveState=active", r"^other-signed-in .*ActiveState=active", r"^container \S+ running ",
           r"^pm2 \S+ online ", r"^tmux \S+ \d+ 0 ")
# his program as one sum, without what running it leaves behind
FOLDER = (f"cd {OLD} && find . -type f -not -path './.venv/*' -not -path '*/__pycache__/*' -exec sha256sum {{}} + "
          "| sort | sha256sum")


def old_bot_allowed() -> bool:
    """Unpacking the old bot in a test machine needs the owner's word; only the one who has it sets this."""
    return os.environ.get("VPC_OLD_BOT") == "1"


def old_bot(who: dict) -> Path:
    """The folder of the bot of today with a made-up `.env`."""
    if not old_bot_allowed():
        raise Held("it unpacks the old bot in a test machine, which needs the owner's yes")
    here = flows.scratch() / "old"
    here.mkdir()
    packed = subprocess.run(["git", "-C", str(tree.REPO), "archive", LIVE_BOT], check=True, capture_output=True)
    subprocess.run(["tar", "-x", "-C", str(here)], input=packed.stdout, check=True)
    for one in [*here.glob("test_*.py"), *here.glob("fake*.py"), here / "conftest.py"]:
        one.unlink(missing_ok=True)
    # girni's bot stands by for mercy (PCS names mercy first), so it keeps what was sent while nobody listened
    (here / ".env").write_text(
        f"TELEGRAM_BOT_TOKEN={who['token']}\nALLOWED_USER_IDS={who['owner']}\nPCS=mercy,{who['pc']}\n"
        f"PC_NAME={who['pc']}\nPROJECTS_ROOT={HOME}/projects\n"
        "CLAUDE_CMD=claude remote-control --spawn same-dir --permission-mode bypassPermissions\n")
    return here


def old_unit(repository: str) -> str:
    """The unit of the old bot as it lies on girni: the repository's, for this user, with his folder below Documents.
    The one more line is for the authority of the test."""
    for was, now in (("/home/mercy/CODE_FILES/Telegram_bot_claude_control", OLD), ("/home/mercy", HOME)):
        repository = repository.replace(was, now)
    repository = re.sub(r"(?m)^(User|Group)=mercy$", rf"\1={USER}", repository)
    return re.sub(r"(?m)^Environment=PYTHONUNBUFFERED=1$",
                  r"\g<0>\nEnvironment=SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt", repository)


async def like_this_pc(world, m=None) -> None:
    """As girni is: 22.04 with X11, a colleague signed in, the bot of today running from his folder with a made-up
    token, pm2 and docker (both in the image) and a service that is none of ours. Like girni it has linger, the
    empty folder of the bot's settings, python3.N-venv, and neither python3-venv nor iw."""
    m, who = m or world.m, world.s.who
    await world.s.prepare(m)                                # pip takes its wheels from the mirror, as the setup does
    await m.put(old_bot(who), OLD)
    unit = flows.scratch() / "claude-rc-bot.service"
    unit.write_text(old_unit(subprocess.run(["git", "-C", str(tree.REPO), "show", f"{LIVE_BOT}:claude-rc-bot.service"],
                                            check=True, capture_output=True, text=True).stdout))
    await m.put(unit, UNIT)
    await sh(m, f"""set -e
venv=$(python3 -c 'import sys; print("python%d.%d-venv" % sys.version_info[:2])')
DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-download $venv >/dev/null
dpkg --remove iw >/dev/null
loginctl enable-linger {USER}
install -d -o {USER} -g {USER} -m 700 {HOME}/.config/claude-rc-bot
install -d -o {USER} -g {USER} {HOME}/projects {HOME}/projects/demo
chown -R {USER}:{USER} {HOME}/Documents; chmod 600 {OLD}/.env
runuser -u {USER} -- python3 -m venv {OLD}/.venv
runuser -u {USER} -- {OLD}/.venv/bin/pip install -q -r {OLD}/requirements.txt
printf '[Unit]\\nDescription=a service of a colleague\\n[Service]\\nExecStart=/bin/sleep infinity\\n\\
[Install]\\nWantedBy=multi-user.target\\n' > /etc/systemd/system/{COLLEAGUE}.service
systemctl daemon-reload
systemctl enable -q --now claude-rc-bot {COLLEAGUE}
{SIGNED_IN}
{SESSION}""", timeout=600)
    await chat(world, "/start", who["pc"])


async def answered_once(world, settle: float = 8) -> None:
    """One /start, one new panel: a second listener that took it too would send its own."""
    told = world.s.telegram

    async def still():
        spoke = [when for when, method, _ in told.asked if method in ("sendmessage", "editmessagetext")]
        return not spoke or time.monotonic() - spoke[-1] >= 3 * case.PATIENCE
    await until("the chat is quiet", still, 90, 0.5)
    since = len(told.asked)
    told.say("/start", world.s.who["owner"])
    await drawn(world, since, world.s.who["pc"], what="/start")
    await pause(settle)
    sent = [args.get("text", "")[:60] for _, method, args in told.asked[since:]
            if method == "sendmessage" and "remove_keyboard" not in str(args.get("reply_markup", ""))]
    assert len(sent) == 1, f"{len(sent)} answers to one /start: {sent}"


async def alive(world, folder: str | None) -> str:
    """Somebody answers, exactly once: one bot process on the PC, in `folder` (None: his folder or ours), one that
    starts with the PC, and one answer to one /start. Says the folder."""
    wanted, found = (folder,) if folder else (OLD, OURS), ""

    async def one():
        nonlocal found
        found = await sh(world.m, BOTS)
        bots = [line.split(" ", 1)[1] for line in found.splitlines() if line]
        return bots[0] if len(bots) == 1 and bots[0] in wanted else None
    try:
        where = await until("one bot", one, 60, 1)
    except AssertionError:
        raise AssertionError(f"not exactly one bot process, in {folder or 'his folder or ours'}: {found!r}") from None
    enabled = (await sh(world.m, "systemctl is-enabled claude-rc-bot || true")).strip()
    assert enabled == "enabled", f"claude-rc-bot is {enabled!r}"
    await answered_once(world)
    return where


async def alive_old(world) -> None:
    """The bot of before runs from his folder again, alone, starts with the PC and answers once."""
    await sh(world.m, f"grep -x 'WorkingDirectory={OLD}' {UNIT}")
    await alive(world, OLD)


def says_old_bot(said: str, pc: str) -> None:
    """The last page after --bot-back: it says that the old bot answers, and offers no second try."""
    pages = re.split(rf"(?m)^{re.escape(pc)} is set up\.$", said)
    assert len(pages) > 1, f"there is no last page: {said[-400:]}"
    page = pages[-1]
    assert re.search(r"(?m)^✓ .*\b[Oo]ld bot\b", page), f"it does not say that the old bot answers:\n{page[:600]}"
    assert not re.search(r"(?m)^✕ The bot\b|Try '[^\n]*' again\?", page), f"it offers a second try:\n{page[:600]}"


async def old_files(m) -> tuple[str, str]:
    """The old bot's folder and its unit, each as one sum: the way back and a removal give both back."""
    return await sh(m, FOLDER), await sh(m, f"sha256sum {UNIT}")


async def app_stays(m) -> str:
    """vpc-root and vpc-agent run and start with the PC: `--bot-back` takes the bot away, not the app."""
    found = await sh(m, "systemctl is-active vpc-root; systemctl is-enabled vpc-root; true")
    found += await sh(m, "systemctl --user is-active vpc-agent; systemctl --user is-enabled vpc-agent; true", user=USER)
    assert found.split() == ["active", "enabled"] * 2, f"vpc-root and vpc-agent do not stay: {found.split()}"
    return found


async def others(m) -> str:
    """What is none of ours, as it runs now: the colleague's service and session, docker, pm2 and the session of tmux."""
    found = await sh(m, OTHERS)
    for running in RUNNING:
        assert re.search(running, found, re.M), f"not all that is none of ours runs ({running}):\n{found}"
    return found
