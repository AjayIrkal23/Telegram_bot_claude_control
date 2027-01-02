"""The machine cases that change files, run by cases/files.py: each (do, proof) takes the side, as the user or as root.
The trash is the desktop's, so it is the user's alone; write and chown are root's alone."""
import shlex

from vpc.tests.data.transfer.onmachine import MINE, ROOTS, does, fixture, walk
from vpc.tests.machines.case import keep, sh, until
from vpc.tests.machines.cases.overview import job, refused
from vpc.tests.machines.machine import USER


async def mkdir(world, side):
    top = await fixture(world, side, "mkdir")
    path = f'{top}/dest/New "folder" \u00fc'
    await does(world, side, "mkdir", {"path": path})
    return path


async def mkdir_proof(world, path, side):
    said = (await sh(world.m, f"stat -c '%F|%U' {shlex.quote(path)}", side.user)).strip()
    keep(world, "mkdir.txt", said)
    assert said == f"directory|{side.user}"


async def rename(world, side):
    top = await fixture(world, side, "rename")
    await does(world, side, "rename", {"path": f"{top}/src/a b", "name": 'renamed "x"'})
    why = await refused(world, f"{side.prefix}.rename", {"path": f"{top}/src/plain.txt", "name": "doc.pdf"}, "refused")
    return top, why


async def rename_proof(world, got, side):
    top, why = got
    said = (await sh(world.m, f"ls -1A {shlex.quote(top)}/src", side.user)).split("\n")
    keep(world, "rename.json", {"ls": said, "over another": why})
    assert 'renamed "x"' in said and "a b" not in said and "plain.txt" in said and "doc.pdf" in said


async def copy(world, side, action="copy"):
    top = await fixture(world, side, action)
    before = await walk(world, side, f"{top}/src")
    answer = await does(world, side, action, {"items": [f"{top}/src"], "dest": f"{top}/dest", "overwrite": False})
    await job(world, answer, 120)
    return top, before


async def copy_proof(world, got, side, action="copy"):
    top, before = got
    after = await walk(world, side, f"{top}/dest/src")
    keep(world, f"{action}.json", {"files": len(before), "after": len(after)})
    assert after == before, "what has arrived is not the same, or belongs to somebody else"
    left = (await world.m.run(f"test -e {shlex.quote(top)}/src", user=side.user))[0] == 0
    assert left is (action == "copy")


async def move(world, side):
    return await copy(world, side, "move")


async def move_proof(world, got, side):
    await copy_proof(world, got, side, "move")


async def delete(world, side):
    top = await fixture(world, side, "delete")
    why = await refused(world, f"{side.prefix}.delete", {"items": [f"{top}/src"]}, "refused")
    await does(world, side, "delete", {"items": [f"{top}/src"], "typed": "src"})
    return top, why


async def delete_proof(world, got, side):
    top, why = got
    said = await sh(world.m, f"ls -A {shlex.quote(top)}", side.user)
    keep(world, "delete.json", {"without the name typed": why, "left": said})
    assert said.split() == ["dest"]


async def chmod(world, side):
    top = await fixture(world, side, "chmod")
    await does(world, side, "chmod", {"items": [f"{top}/src/a b"], "mode": "0700", "recursive": True, "typed": "a b"})
    return top


async def chmod_proof(world, top, side):
    said = await sh(world.m, f"cd {shlex.quote(top)}/src && stat -c '%a' 'a b' 'a b/two/three/deep.txt' plain.txt",
                    side.user)
    keep(world, "chmod.txt", said)
    modes = said.split()
    assert modes[:2] == ["700", "700"] and modes[2] != "700"


async def thrown(world, row: str) -> tuple[str, str]:
    top = await fixture(world, MINE, row)
    path = f"{top}/src/plain.txt"
    await world.d.act("files.trash", {"items": [path]})

    async def there():
        return "plain" in await sh(world.m, "gio list trash:///", USER)
    await until("the file is in the trash of the desktop", there, 30, 1)
    return top, path


async def listed(world, path: str) -> dict:
    found = await world.d.act("files.trash_list", {})
    return next(row for row in found["rows"] if row.get("path") == path)


async def trash(world):
    return await thrown(world, "trash")


async def trash_proof(world, got):
    top, path = got
    said = await sh(world.m, "gio list trash:///", USER)
    keep(world, "trash.txt", said)
    assert (await world.m.run(f"test -e {shlex.quote(path)}", user=USER))[0] != 0


async def trash_list(world):
    _, path = await thrown(world, "trash_list")
    return await listed(world, path)


async def trash_list_proof(world, row):
    said = await sh(world.m, "gio list -a trash::orig-path trash:///", USER)
    keep(world, "row.json", {"the app": row, "gio": said})
    assert row["uri"].startswith("trash:///") and row["path"] in said


async def restore(world):
    _, path = await thrown(world, "restore")
    await world.d.act("files.restore", {"uris": [(await listed(world, path))["uri"]]})
    return path


async def restore_proof(world, path):
    said = await sh(world.m, f"head -1 {shlex.quote(path)}", USER)
    keep(world, "restored.txt", said)
    assert said.strip() == "hello vpc"


async def empty(world):
    await thrown(world, "trash_empty")
    await world.d.act("files.trash_empty", {})


async def empty_proof(world, _):
    said = await sh(world.m, "gio list trash:///", USER)
    keep(world, "trash.txt", said or "empty")
    assert said.strip() == ""


async def write(world):
    top = await fixture(world, ROOTS, "write")
    path = f"{top}/dest/new.conf"
    first = await does(world, ROOTS, "write", {"path": path, "text": "one\n", "sha256": ""})
    second = await does(world, ROOTS, "write", {"path": path, "text": "two\n", "sha256": first["sha256"]})
    why = await refused(world, "rfiles.write", {"path": path, "text": "three\n", "sha256": first["sha256"]}, "busy")
    return path, second, why


async def write_proof(world, got):
    path, second, why = got
    at = shlex.quote(path)
    said = await sh(world.m, f"stat -c %U {at}; cat {at}; sha256sum {at}")
    keep(world, "write.json", {"system": said, "over another version": why})
    assert said.startswith("root\ntwo\n") and second["sha256"] in said


async def chown(world):
    top = await fixture(world, ROOTS, "chown")
    path = f"{top}/src/plain.txt"
    await does(world, ROOTS, "chown", {"items": [path], "owner": USER, "group": USER, "recursive": False})
    return path


async def chown_proof(world, path):
    said = (await sh(world.m, f"stat -c %U:%G {shlex.quote(path)}")).strip()
    keep(world, "owner.txt", said)
    assert said == f"{USER}:{USER}"
