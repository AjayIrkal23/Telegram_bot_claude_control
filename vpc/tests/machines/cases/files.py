"""The rows of files as the user and as root (contracts 10.3, 22.6): `stat`, `sha256sum`, `ls`, `du` and `gio` in the
machine are the proof. The fixtures stand in vpc/tests/data/transfer/onmachine.py, what changes a file in changing.py."""
import base64
import json
import shlex

from vpc.tests.data.transfer import changing
from vpc.tests.data.transfer.onmachine import MINE, ROOTS, does, fixture, fresh, python
from vpc.tests.machines.case import Case, keep, sh
from vpc.tests.machines.cases.overview import act, job, refused

LISTING = ("import json, os, sys\n"
           "print(json.dumps(sorted(os.fsencode(n).decode('utf-8', 'replace') for n in os.listdir(sys.argv[1]) "
           "if n[0] != '.')))")


async def _list(world, side):
    top = await fixture(world, side, "list")
    found = await does(world, side, "list", {"path": f"{top}/src", "hidden": False, "sort": "name", "desc": False,
                                             "page": 0})
    return found, json.loads(await python(world, LISTING, f"{top}/src", user=side.user))


async def _list_proof(world, got, side):
    found, shown = got
    keep(world, "list.json", found)
    assert sorted(one["name"] for one in found["entries"]) == shown, "the listing is not what ls sees"
    bad = next(one for one in found["entries"] if "\ufffd" in one["name"])
    assert base64.urlsafe_b64decode(bad["b"] + "==") == b"bad-\xff-name.bin", "the bytes of the name are lost"
    assert next(one for one in found["entries"] if one["name"] == "link")["type"] == "link"


async def _stat(world, side):
    top = await fixture(world, side, "stat")
    return top, await does(world, side, "stat", {"path": f"{top}/src/big.bin"})


async def _stat_proof(world, got, side):
    top, found = got
    size, user = (await sh(world.m, f"stat -c '%s %U' {shlex.quote(top)}/src/big.bin", side.user)).split()
    keep(world, "stat.json", found)
    assert (found["size"], found["owner"], found["type"]) == (int(size), user, "file")


async def _read(world, side):
    top = await fixture(world, side, "read")
    whole = await does(world, side, "read", {"path": f"{top}/src/plain.txt", "offset": 0, "limit": 262144,
                                             "tail": False})
    end = await does(world, side, "read", {"path": f"{top}/src/big.bin", "offset": 0, "limit": 100, "tail": True})
    return top, whole, end


async def _read_proof(world, got, side):
    top, whole, end = got
    at = shlex.quote(f"{top}/src")
    digest = (await sh(world.m, f"sha256sum {at}/plain.txt", side.user)).split()[0]
    tail = (await sh(world.m, f"tail -c 100 {at}/big.bin | base64 -w0", side.user)).strip()
    keep(world, "read.json", {"sha256": whole.get("sha256"), "system": digest})
    assert whole["sha256"] == digest and whole["text"].startswith("hello vpc") and not whole["binary"]
    assert end["binary"] and end["b64"] == tail and end["size"] == 5 << 20


async def _search(world, side):
    top = await fixture(world, side, "search")
    named = await does(world, side, "search", {"root": f"{top}/src", "q": "deep", "content": False})
    named = await job(world, named, 120)
    held = await does(world, side, "search", {"root": f"{top}/src", "q": "needle", "content": True})
    return top, named, await job(world, held, 120)


async def _search_proof(world, got, side):
    top, named, held = got
    keep(world, "search.json", {"by name": named.get("rows"), "by content": held.get("rows")})
    deep = f"{top}/src/a b/two/three/deep.txt"
    assert [row["path"] for row in named["rows"]] == [deep]
    assert [(row["path"], row["line"]) for row in held["rows"]] == [(deep, 1)]


async def _du(world, side):
    top = await fixture(world, side, "du")
    answer = await does(world, side, "du", {"path": f"{top}/src"})
    return top, await job(world, answer, 120)


async def _du_proof(world, got, side):
    top, done = got
    said = await sh(world.m, f"du -x -D -B1 --max-depth=1 {shlex.quote(top)}/src", side.user)
    keep(world, "du.json", {"rows": done.get("rows"), "du": said})
    there = {line.split("\t")[1]: int(line.split("\t")[0]) for line in said.strip().split("\n")}
    assert {row["path"]: row["bytes"] for row in done["rows"]} == there
    assert there[f"{top}/src"] > 5 << 20, "the 5 MB are not counted"


async def _places(world):
    await fresh(world)
    return await world.d.act("files.places", {})


async def _places_proof(world, found):
    keep(world, "places.json", found)
    by = {row["id"]: row for row in found["rows"]}
    assert set(by) >= {"home", "projects", "downloads", "trash", "drives", "root"}
    assert by["home"]["path"] == "/home/tester" and by["root"]["path"] == "/"


async def _preview(world):
    top = await fixture(world, MINE, "preview")
    return {name: await world.d.act("files.preview", {"path": f"{top}/src/{name}"})
            for name in ("pic.png", "doc.pdf", "clip.mp4")}


async def _preview_proof(world, found):
    keep(world, "preview.json", {name: {**got, "data_url": got["data_url"][:60]} for name, got in found.items()})
    magic = {"image/png": b"\x89PNG", "image/jpeg": b"\xff\xd8\xff"}
    for name, got in found.items():
        head, _, body = got["data_url"].partition(";base64,")
        assert base64.b64decode(body).startswith(magic[head.removeprefix("data:")]), f"{name}: no picture"
    assert found["doc.pdf"]["pages"] == 1


async def _chat_may(world):
    """What the page asks for, which would forget it with its next start."""
    await fresh(world)
    until = (await act(world, "vpc.chat.files", {"minutes": 5}))["until"]
    open_ = await act(world, "chat.files")
    await act(world, "vpc.chat.close")
    return until, open_["until"], (await act(world, "chat.files"))["until"]


async def _chat_may_proof(world, got):
    keep(world, "until.json", {"allowed": got[0], "asked": got[1], "after closing": got[2]})
    assert got[0] > 0 and got[1] == got[0] and got[2] is None


async def _chat_folder(world):
    folder = f"{await fixture(world, MINE, 'chat_folder')}/dest"

    async def say(on: bool) -> list:
        return (await act(world, "chat.folder", {"path": folder, "on": on}))["folders"]
    allowed = await say(True)
    kept = await sh(world.m, "cat /home/tester/.local/state/vpc/chat-folders.json", "tester")
    hidden = await refused(world, "chat.folder", {"path": "/home/tester/.ssh", "on": True}, "refused")
    return folder, allowed, json.loads(kept)["folders"], hidden, await say(False)


async def _chat_folder_proof(world, got):
    folder, allowed, kept, why, after = got
    keep(world, "folders.json", {"allowed": allowed, "on the PC": kept, "a hidden one": why, "taken back": after})
    assert folder in allowed and folder in kept and folder not in after


def _sided(do, proof, side) -> Case:
    async def ran(world):
        return await do(world, side)

    async def proved(world, got):
        await proof(world, got, side)
    return Case(ran, proved)


BOTH = {"list": (_list, _list_proof), "stat": (_stat, _stat_proof), "read": (_read, _read_proof),
        "search": (_search, _search_proof), "du": (_du, _du_proof)}
BOTH |= {name: (getattr(changing, name), getattr(changing, f"{name}_proof"))
         for name in ("mkdir", "rename", "copy", "move", "delete", "chmod")}
CASES = {
    "files.places": Case(_places, _places_proof), "files.preview": Case(_preview, _preview_proof),
    "chat.files": Case(_chat_may, _chat_may_proof), "chat.folder": Case(_chat_folder, _chat_folder_proof),
    **{f"files.{name}": Case(getattr(changing, name), getattr(changing, f"{name}_proof"))
       for name in ("trash", "trash_list", "restore")},
    "files.trash_empty": Case(changing.empty, changing.empty_proof),
    "rfiles.write": Case(changing.write, changing.write_proof),
    "rfiles.chown": Case(changing.chown, changing.chown_proof),
    **{f"{side.prefix}.{name}": _sided(do, proof, side) for side in (MINE, ROOTS)
       for name, (do, proof) in BOTH.items()},
}
