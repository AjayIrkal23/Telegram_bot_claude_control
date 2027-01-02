"""The rows of the editor and of git (contracts 23), on a repository made by the case with the git of this Ubuntu:
`cat`, `sha256sum`, `git` and `grep` are the proof. Once git is taken away: that part is then absent, nothing else."""
import asyncio
import shlex

from vpc.tests.data.transfer.onmachine import fresh
from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.overview import job, refused, topic
from vpc.tests.machines.machine import USER

PROJECTS = "/home/tester/projects"
MADE = r"""
set -e
rm -rf "$1"; mkdir -p "$1/sub"; cd "$1"
git init -q -b main; git config user.email t@example.com; git config user.name tester
printf 'one\ntwo\nthe needle here\n' > a.txt
echo 'const x = 1;' > sub/b.ts
printf 'API_TOKEN=abcdef123456\n' > .env
printf 'node_modules/\n.env\n' > .gitignore
git add a.txt sub/b.ts .gitignore; git commit -qm first
printf 'one\ntwo changed\nthe needle here\n' > a.txt
echo new > new.txt
"""


async def repo(world, name: str) -> str:
    await fresh(world)
    path = f"{PROJECTS}/{name}"
    await sh(world.m, f"bash -s {shlex.quote(path)} <<'VPC_SH'\n{MADE}\nVPC_SH", USER)
    return path


async def mine(world, command: str) -> str:
    return await sh(world.m, command, USER)


async def _open(world):
    root = await repo(world, "code-open")
    text = await world.d.act("code.open", {"path": f"{root}/a.txt"})
    return root, text, await world.d.act("code.open", {"path": f"{root}/.env"}), await world.d.act(
        "code.open", {"path": root})


async def _open_proof(world, got):
    root, text, env, folder = got
    system = (await mine(world, f"sha256sum {root}/a.txt")).split()[0]
    keep(world, "open.json", {"file": text, "env is secret": env["secret"], "folder": folder, "sha256": system})
    assert text["text"] == "one\ntwo changed\nthe needle here\n" and text["sha256"] == system
    assert text["project"] == {"root": root, "name": "code-open", "git": True}
    assert env["secret"] is True and text["secret"] is False and folder["dir"] is True


async def _save(world):
    root = await repo(world, "code-save")
    path = f"{root}/a.txt"
    opened = await world.d.act("code.open", {"path": path})
    saved = await world.d.act("code.save", {"path": path, "text": "saved \u00fc\r\nsecond", "sha256": opened["sha256"]})
    why = await refused(world, "code.save", {"path": path, "text": "over it", "sha256": opened["sha256"]}, "busy")
    return path, saved, why


async def _save_proof(world, got):
    path, saved, why = got
    said = await mine(world, f"base64 -w0 {path}; echo; sha256sum {path}")
    keep(world, "save.json", {"answer": saved, "system": said, "over a version he has not seen": why})
    assert said.split()[0] == "c2F2ZWQgw7wNCnNlY29uZA==" and said.split()[1] == saved["sha256"]


async def _names(world):
    root = await repo(world, "code-names")
    return root, await world.d.act("code.names", {"root": root})


async def _names_proof(world, got):
    root, found = got
    there = (await mine(world, f"git -C {root} ls-files -co --exclude-standard")).split()
    keep(world, "names.json", {"the app": found, "git": there})
    assert sorted(found["names"]) == sorted(there) and not found["more"]


async def _search(world):
    root = await repo(world, "code-search")
    answer = await world.d.act("code.search", {"root": root, "q": "needle", "case": False, "word": True,
                                               "regex": False, "only": []})
    return root, await job(world, answer, 120)


async def _search_proof(world, got):
    root, done = got
    said = (await mine(world, f"cd {root} && grep -rn --exclude-dir=.git needle .")).strip()
    keep(world, "search.json", {"rows": done["rows"], "grep": said})
    assert said == "./a.txt:3:the needle here"
    assert [(row["path"].removeprefix(f"{root}/"), row["line"], row["len"]) for row in done["rows"]] == [("a.txt", 3, 6)]


async def _diff(world):
    root = await repo(world, "code-diff")
    return root, await world.d.act("code.diff", {"path": f"{root}/a.txt", "base": "head"})


async def _diff_proof(world, got):
    root, found = got
    keep(world, "diff.json", found)
    assert found["old"] == await mine(world, f"git -C {root} show HEAD:a.txt")
    assert found["new"] == await mine(world, f"cat {root}/a.txt")


async def _watched(world):
    """The topic of the open files: what Claude writes beside him shows within one look."""
    root = await repo(world, "code-files")
    path = f"{root}/a.txt"
    world.d._data(await world.d.ask("sub", topic="code_files", args={"paths": [path]}))
    number = world.d.number
    before = (await world.d.wait("ev", number, seconds=20))["data"]
    await mine(world, f"echo another >> {path}")

    async def changed():
        found = (await world.d.wait("ev", number, seconds=20))["data"]
        return found if found != before else None
    after = await until("the change shows", changed, 40, 0.1)
    await world.d.ws.send_json({"t": "unsub", "id": number})
    return path, before, after


async def _watched_proof(world, got):
    path, before, after = got
    system = (await mine(world, f"sha256sum {path}")).split()[0]
    keep(world, "watched.json", {"before": before, "after": after, "sha256": system})
    assert after["rows"][0]["sha256"] == system != before["rows"][0]["sha256"]


async def _git(world):
    root = await repo(world, "code-git")
    with_git = await topic(world, "git", {"path": root})
    await sh(world.m, "mv /usr/bin/git /usr/bin/git.away")
    try:
        await asyncio.sleep(1)
        without = await topic(world, "git", {"path": root})
        still = await world.d.act("code.open", {"path": f"{root}/a.txt"})
    finally:
        await sh(world.m, "mv /usr/bin/git.away /usr/bin/git")
    return root, with_git, without, still


async def _git_proof(world, got):
    root, found, without, still = got
    branch = (await mine(world, f"git -C {root} rev-parse --abbrev-ref HEAD")).strip()
    status = await mine(world, f"git -C {root} status --porcelain")
    keep(world, "git.json", {"the app": found, "git status": status, "without git": without})
    assert found["branch"] == branch == "main"
    assert sorted(row["path"] for row in found["rows"]) == sorted(line[3:] for line in status.splitlines())
    assert (without["root"], without["why"]) == (None, "no_git") and still["text"].startswith("one\n")


CASES = {
    "code.open": Case(_open, _open_proof), "code.save": Case(_save, _save_proof),
    "code.names": Case(_names, _names_proof), "code.search": Case(_search, _search_proof),
    "code.diff": Case(_diff, _diff_proof), "topic.code_files": Case(_watched, _watched_proof),
    "topic.git": Case(_git, _git_proof),
}
