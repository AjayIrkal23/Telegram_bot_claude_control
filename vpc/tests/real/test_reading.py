"""What only looks (tests.md 3): the figures, the parsers on what this PC's programs really print, every settings row
against this PC's schemas, its monitors, and what is protected. It may run on a shared PC before anything is installed:
the only writes go into a private keyfile."""
import asyncio
import json
import os
from fnmatch import fnmatch
from pathlib import Path

import pytest

from vpc.agent.areas import Areas, screen, settings
from vpc.agent.areas.settings_rows import ROWS
from vpc.agent.context import Topic, VpcError, settled
from vpc.agent.desktop import gs
from vpc.agent.system import containers
from vpc.common import protect
from vpc.common.protect_rules import GIRNI_DEPENDS
from vpc.tests.data.desktop.private import private_env, tripwire
from vpc.tests.real import book

REPO = Path(__file__).resolve().parents[3]
ROOT_SOCKET = Path("/run/vpc/root.sock")
SHELLS = ("bash", "zsh", "sh", "dash", "fish", "gnome-terminal-server")


def empty(value, path: str = ""):
    """The names of the figures that are not there."""
    if value is None or value == [] or value == {}:
        yield path
    elif isinstance(value, dict):
        for key, inside in value.items():
            yield from empty(inside, f"{path}.{key}" if path else key)
    elif isinstance(value, list) and isinstance(value[0], dict):
        yield from empty(value[0], path)


def test_the_live_figures_are_numbers_from_one_reading_with_nobody_subscribed(pc):
    got = {name: pc.run(settled(pc.areas.topics[name].read(pc.ctx, {}))) for name in ("live", "slow", "identity")}
    cpu, memory = got["live"]["cpu"]["pct"], got["live"]["mem"]["total"]
    assert isinstance(cpu, (int, float)) and memory > 0
    missing = [name for part, figures in got.items() for name in empty(figures, part)]
    book.said.append(f"this PC has no figure for: {', '.join(missing) or 'nothing'}")
    for name in got:
        book.note(f"topic.{name}")


def asked(pc, name: str) -> list[dict]:
    """The arguments under which a topic is read; none: there is nothing on this PC to ask about."""
    def first(topic: str) -> dict | None:
        rows = pc.run(settled(pc.areas.topics[topic].read(pc.ctx, {})))["rows"]
        return rows[0] if rows else None
    if name == "services":
        return [{"scope": "system"}, {"scope": "user"}]
    if name == "container_logs":
        return [{"id": box["id"], "follow": False}] if (box := first("containers")) else []
    if name == "claude_session":
        return [{"key": session["key"]}] if (session := first("claude")) else []
    if name == "git":
        return [{"path": str(REPO)}]
    if name == "code_files":
        return [{"paths": [str(REPO / "CLAUDE.md")]}]
    return [{}]


async def first_of(topic, ctx, args: dict):
    if isinstance(topic, Topic):
        return await settled(topic.read(ctx, args))
    got = asyncio.get_running_loop().create_future()

    async def emit(data):
        if not got.done():
            got.set_result(data)
    stream = asyncio.ensure_future(topic.run(ctx, args, emit))
    try:
        await asyncio.wait({stream, got}, timeout=15, return_when=asyncio.FIRST_COMPLETED)
        if got.done():
            return got.result()
        if stream.done():
            stream.result()
        raise AssertionError("no first message")
    finally:
        stream.cancel()
        await asyncio.gather(stream, return_exceptions=True)


@pytest.mark.parametrize("name", sorted(Areas().topics))
def test_a_topic_reads_what_this_pc_prints(pc, name):
    if name.startswith("container") and containers.running() and not os.access(containers.SOCKET, os.W_OK):
        pytest.skip("Docker runs and this user may not talk to it")     # the app then has no page for it
    if name == "pcs" and not getattr(pc.ctx.app, "peers", None):
        pytest.skip("the list of PCs needs the links of the running agent; this test starts none")
    wanted = asked(pc, name)
    if not wanted:
        pytest.skip("there is nothing on this PC to ask about")
    for args in wanted:
        try:
            got = pc.run(first_of(pc.areas.topics[name], pc.ctx, args))
        except VpcError as error:
            if error.code == "not_supported":
                book.note(f"topic.{name}", "not here", str(error))
                pytest.skip(str(error))
            if not ROOT_SOCKET.exists() and "root service" in str(error):
                pytest.skip("vpc-root is not installed here")
            if name == "guard":
                pytest.skip("no Face Guard answers on this PC")
            raise
        json.dumps(got)                                      # what cannot be sent to a phone raises here
    book.note(f"topic.{name}")


def test_every_panel_lists_its_rows_or_says_why_not(pc):
    listed = {}
    for panel in sorted({row.panel for row in ROWS}):
        listed |= {row["id"]: row for row in pc.run(settings.listing(pc.ctx, {"panel": panel}), 60)}
    pc.run(settings.index(pc.ctx, {}), 60)
    absent = sorted(f"{name} ({row['absent']})" for name, row in listed.items() if row.get("absent"))
    lacking = sorted({row.id for row in ROWS} - set(listed))
    book.said.append(f"settings rows that say why not: {'; '.join(absent) or 'none'}")
    book.said.append(f"settings rows that this PC does not show: {', '.join(lacking) or 'none'}")
    book.note("settings.list")
    book.note("settings.index")


def other(found: dict):
    """Another value of the kind that the schema says."""
    value, kind = found["value"], found["type"]
    if choices := found.get("choices"):
        return next((one for one in choices if one != value), value)
    if kind == "b":
        return not value
    if kind in ("n", "q", "i", "u", "x", "t", "d"):
        step = 0.25 if kind == "d" else 1
        _, high = found.get("range") or (0, value + step)
        return value + step if value + step <= high else value - step
    if kind == "s":
        return "#00ff00" if value != "#00ff00" else "#0000ff"
    if kind == "as":
        return value[:-1] if value else ["vpc-test"]
    if kind == "a(ss)":
        return [*value, ["xkb", "de"]]
    return value


def test_every_settings_key_is_written_read_back_and_reset_in_a_private_keyfile(pc, tmp_path):
    env = private_env(tmp_path) | {"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}
    tripwire(env)
    keys = [(row.id, one) for row in ROWS for one in row.keys]

    def batch(ops: list) -> list:
        return pc.run(gs.batch(pc.ctx, ops, env), 60)
    found = batch([gs.op("read", one) for _, one in keys])
    lacking = sorted({f"{name} ({one[0]} {one[1]})" for (name, one), got in zip(keys, found) if not got["ok"]})
    book.said.append(f"keys that this PC's schemas lack: {', '.join(lacking) or 'none'}")
    todo = [(name, one, other(got)) for (name, one), got in zip(keys, found)
            if got["ok"] and got["writable"] and other(got) != got["value"]]
    assert todo
    wrong = []
    for name, one, value in todo:
        written, after, _, back = batch([gs.op("write", one, value=value), gs.op("read", one),
                                         gs.op("reset", one), gs.op("read", one)])
        if not written["ok"]:
            wrong.append(f"{name} {one[0]} {one[1]}: refused, {written['why']}")
        elif json.dumps(after["value"]) != json.dumps(value):
            wrong.append(f"{name} {one[0]} {one[1]}: reads back another value")
        elif back["user"]:
            wrong.append(f"{name} {one[0]} {one[1]}: stays set after the reset")
    book.said.append(f"{len(todo)} keys were written, read back and reset")
    assert not wrong, "\n".join(wrong)


def test_the_monitors_are_named(pc):
    rows = pc.run(screen.monitors(pc.ctx))
    if not rows:
        pytest.skip("nobody is logged in to a desktop at this PC")
    book.said.append(f"monitors: {', '.join(row['id'] for row in rows)}")
    book.note("topic.monitors")


def others_programs() -> list[int]:
    """What colleagues depend on and what runs in a terminal window: nothing starts it again."""
    found = []
    for entry in filter(str.isdigit, os.listdir("/proc")):
        try:
            name = os.path.basename(Path(f"/proc/{entry}/cmdline").read_bytes().split(b"\0")[0].decode(errors="replace"))
        except OSError:
            continue
        if any(fnmatch(name, pattern) for pattern in GIRNI_DEPENDS["process"]):
            found.append(int(entry))
    return found


def above(pid: int) -> list[int]:
    """The shells and the terminal server that the program runs in."""
    found = []
    while pid > 1:
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_bytes().rsplit(b")", 1)[1].split()[1])
            name = os.path.basename(Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0].decode(errors="replace"))
        except (OSError, ValueError, IndexError):
            break
        if name.lstrip("-") in SHELLS:
            found.append(pid)
    return found


def test_what_colleagues_run_and_what_it_runs_in_cannot_be_ended_by_a_plain_tap():
    running = others_programs()
    if not running:
        pytest.skip("none of those programs runs on this PC")
    checked = sorted(set(running) | {one for pid in running for one in above(pid)})
    levels = protect.check_pids(checked, "a PC that no list names")     # such a PC counts as shared
    weak = [pid for pid in checked if levels.get(pid, ("",))[0] not in ("danger", "refuse")]
    book.said.append(f"{len(running)} programs of others, {len(checked) - len(running)} shells or terminals above them")
    assert not weak, f"a plain tap could end the processes {weak}"
