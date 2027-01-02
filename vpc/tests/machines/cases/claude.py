"""The rows of the page Claude (contracts 21) with the fake `claude` and `gh` of the bot's tests: the tmux of the bot
(`tmux -L claude-rc`), ~/fake and ~/.claude.json are the proof. No real login of Claude or GitHub."""
import asyncio
import json
import shlex

from vpc.tests.data.transfer.onmachine import fresh
from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.overview import job, rows, topic
from vpc.tests.machines.machine import USER

DEMO = "/home/tester/projects/demo"
CHAT = "11111111-2222-3333-4444-555555555555"
EMAIL = "b@example.com"


async def mine(world, command: str) -> str:
    return await sh(world.m, command, USER)


async def clean(world) -> None:
    """No session of the bot runs and the fakes are as after the setup."""
    await fresh(world)
    await mine(world, "tmux -L claude-rc kill-server 2>/dev/null; rm -rf ~/fake; mkdir -p ~/fake")


async def past_chat(world) -> None:
    line = json.dumps({"type": "user", "cwd": DEMO, "message": {"role": "user", "content": "a chat of yesterday"}},
                      separators=(",", ":"))
    folder = "~/.claude/projects/" + "".join(c if c.isalnum() else "-" for c in DEMO)
    await mine(world, f"mkdir -p {folder} && echo {shlex.quote(line)} > {folder}/{CHAT}.jsonl")


async def sessions(world) -> str:
    rc, out, _ = await world.m.run("tmux -L claude-rc ls 2>&1", user=USER)
    return out


async def opened(world, chat: str | None = None) -> dict:
    answer = await world.d.act("claude.open", {"name": "demo"} | ({"chat": chat} if chat else {}))
    return (await job(world, answer, 120))["rows"][0]


async def running(world) -> dict:
    await clean(world)
    return await opened(world)


async def _projects(world):
    await fresh(world)
    return await world.d.act("claude.projects", {})


async def _projects_proof(world, found):
    said = (await mine(world, "ls ~/projects")).split()
    keep(world, "projects.json", {"the app": found, "ls": said})
    assert found["root"] == "/home/tester/projects" and sorted(found["names"]) == sorted(said)


async def _project(world):
    await clean(world)
    await past_chat(world)
    return await world.d.act("claude.project", {"name": "demo"})


async def _project_proof(world, found):
    keep(world, "project.json", found)
    assert (found["folder"], found["session"]) == (DEMO, None)
    assert [(one["id"], one["title"]) for one in found["chats"]] == [(CHAT, "a chat of yesterday")]


async def _open(world):
    await clean(world)
    await past_chat(world)
    await world.d.act("claude.project", {"name": "demo"})
    return await opened(world, CHAT)


async def _open_proof(world, row):
    ran, said = await mine(world, "cat ~/fake/ran"), await sessions(world)
    keep(world, "open.json", {"row": row, "started": ran, "tmux": said})
    assert row["state"] == "running" and row["url"] == "https://claude.ai/code/session_RESUMED" and "rc-demo" in said
    assert f"{DEMO}|" in ran and f"--resume {CHAT}" in ran


async def _stop(world):
    row = await running(world)
    await job(world, await world.d.act("claude.stop", {"key": row["key"]}), 180)
    return row


async def _stop_proof(world, row):
    said, keys = await sessions(world), await mine(world, "cat ~/fake/keys")
    keep(world, "stop.json", {"tmux": said, "keys": keys})
    assert "rc-demo" not in said and keys.split(), "it was not asked to end by Ctrl-C"


async def _clear(world):
    row = await running(world)
    await mine(world, "tmux -L claude-rc send-keys -t =rc-demo: C-c")

    async def ended():
        found = await rows(world, "claude")
        return next((one for one in found if one["key"] == row["key"] and one["dead"]), None)
    await until("the session has ended by itself", ended, 40, 2)
    await world.d.act("claude.clear", {"key": row["key"]})
    return row


async def _clear_proof(world, row):
    said, listed = await sessions(world), await rows(world, "claude")
    keep(world, "clear.json", {"tmux": said, "topic": listed})
    assert "rc-demo" not in said and row["key"] not in [one["key"] for one in listed]


async def _older(world):
    await running(world)
    await asyncio.sleep(2)
    now = int(await mine(world, "date +%s"))                  # by the clock of that PC: a moment to come is refused
    found = await job(world, await world.d.act("claude.stop_older", {"before": now}), 180)
    return found["rows"]


async def _older_proof(world, found):
    said = await sessions(world)
    keep(world, "older.json", {"rows": found, "tmux": said})
    assert found == [{"stopped": 1}] and "rc-demo" not in said


async def _account(world):
    await clean(world)
    given = json.dumps({"oauthAccount": {"emailAddress": "a@example.com", "planDisplayName": "Max"}})
    await mine(world, f"echo {shlex.quote(given)} > ~/.claude.json; echo octo > ~/fake/gh-user")
    return await world.d.act("claude.account", {})


async def _account_proof(world, found):
    keep(world, "account.json", found)
    assert found == {"claude": "a@example.com (Max)", "github": "octo"}


async def _login(world):
    await clean(world)
    return await world.d.act("claude.login", {"email": EMAIL})


async def _login_proof(world, found):
    ran = await mine(world, "cat ~/fake/ran")
    keep(world, "login.json", {"the app": found, "started": ran})
    assert f"login_hint={EMAIL}" in found["url"] and "auth login" in ran and EMAIL in ran


async def _code(world):
    await _login(world)
    number = (await mine(world, "wc -l < ~/fake/logins")).strip()
    return await world.d.act("claude.login_code", {"text": f"-good-code-{number}-abcdef#state-{number}-0123456789"})


async def _code_proof(world, found):
    said = await mine(world, "cat ~/.claude.json")
    keep(world, "code.json", {"the app": found, "~/.claude.json": said})
    assert found["result"] == "ok" and json.loads(said)["oauthAccount"]["emailAddress"] == EMAIL
    audit = await sh(world.m, "cat /var/log/vpc/audit-*.log")
    journal = await sh(world.m, "journalctl --no-pager -q _SYSTEMD_USER_UNIT=vpc-agent.service")
    assert "claude.login_code" in audit and "good-code" not in audit + journal, "the code was written down"


async def _github(world):
    await clean(world)
    return await world.d.act("github.login", {})


async def _github_proof(world, found):
    ran = await mine(world, "cat ~/fake/gh-ran")
    keep(world, "github.json", {"the app": found, "gh": ran})
    assert found["code"].startswith("AB12-") and found["url"] == "https://github.com/login/device"
    assert "auth login" in ran


async def _result(world):
    found = await _github(world)
    await mine(world, "echo ok > ~/fake/gh-entered")

    async def over():
        got = await world.d.act("github.result", {"code": found["code"]})
        return got if got["state"] != "pending" else None
    return await until("the code was entered", over, 90, 1)


async def _result_proof(world, found):
    said = (await mine(world, "cat ~/fake/gh-user")).strip()
    keep(world, "result.json", {"the app": found, "gh api user": said})
    assert (found["state"], found["user"], said) == ("ok", "octo", "octo")


async def _claude(world):
    row = await running(world)
    return row, await topic(world, "claude")


async def _claude_proof(world, got):
    row, found = got
    said = await sessions(world)
    keep(world, "claude.json", {"topic": found, "tmux": said})
    assert [(one["key"], one["label"], one["dead"]) for one in found["rows"]] == [(row["key"], "demo", False)]
    assert said.startswith("rc-demo:")


async def _one(world):
    row = await running(world)
    return row, await topic(world, "claude_session", {"key": row["key"]})


async def _one_proof(world, got):
    row, found = got
    keep(world, "session.json", found)
    assert found["url"] == row["url"] and found["url"].startswith("https://claude.ai/code") and not found["dead"]


CASES = {
    "claude.projects": Case(_projects, _projects_proof), "claude.project": Case(_project, _project_proof),
    "claude.open": Case(_open, _open_proof), "claude.stop": Case(_stop, _stop_proof),
    "claude.clear": Case(_clear, _clear_proof), "claude.stop_older": Case(_older, _older_proof),
    "claude.account": Case(_account, _account_proof), "claude.login": Case(_login, _login_proof),
    "claude.login_code": Case(_code, _code_proof), "github.login": Case(_github, _github_proof),
    "github.result": Case(_result, _result_proof), "topic.claude": Case(_claude, _claude_proof),
    "topic.claude_session": Case(_one, _one_proof),
}
