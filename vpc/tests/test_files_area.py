"""files.* as the app meets them: the real agent, a scratch folder, every answer in the shape of contracts 10.3. The rules
themselves are tried in test_common_files*.py."""
import asyncio
import base64
import hashlib
import json
import os
import time

from test_agent_core_world import World, eventually

from vpc.agent.areas import files
from vpc.common.protocol import b64u

ENTRY = {"name", "type", "size", "mtime", "mode", "owner"}


def scenario(work):
    def test(tmp_path, monkeypatch):
        home = tmp_path / "home"
        home.mkdir()
        monkeypatch.setenv("HOME", str(home))

        async def run():
            async with World(areas={"files": files}, env={"HOME": str(home)}) as w:
                w.b = await w.browser(unlocked=True)
                await work(w, tmp_path)
        asyncio.run(run())
    test.__name__, test.__doc__ = work.__name__, work.__doc__
    return test


async def do(w, act, **args):
    answer = await w.b.req(act, **args)
    assert answer["ok"], answer
    return answer["data"]


async def refused(w, act, **args):
    answer = await w.b.req(act, **args)
    assert not answer["ok"], answer
    return answer["code"], answer["extra"].get("reason")


async def finished(w, answer) -> dict:
    assert set(answer) == {"job"}
    w.later(1)                          # the core sorts jobs by the second and keeps the rows of the last three
    await eventually(lambda: w.app.jobs.all[answer["job"]]["state"] != "running", 20)
    return w.app.jobs.all[answer["job"]]


async def listing(w, path, **more):
    return await do(w, "files.list", path=str(path), **{"hidden": False, "sort": "name", "desc": False, "page": 0, **more})


@scenario
async def test_list_and_stat(w, tmp_path):
    (tmp_path / "b.txt").write_text("hello")
    (tmp_path / "Album").mkdir()
    (tmp_path / ".hidden").touch()
    (tmp_path / "link").symlink_to("/etc/passwd")
    raw = os.path.join(os.fsencode(tmp_path), b"caf\xe9.txt")
    with open(raw, "wb") as file:
        file.write(b"x")
    found = await listing(w, tmp_path)
    assert set(found) == {"path", "parent", "entries", "total", "page_size"} and found["page_size"] == 200
    assert [entry["name"] for entry in found["entries"]] == ["Album", "home", "b.txt", "caf\ufffd.txt", "link"]
    by_name = {entry["name"]: entry for entry in found["entries"]}
    assert set(by_name["b.txt"]) == ENTRY and by_name["b.txt"]["type"] == "file" and by_name["b.txt"]["size"] == 5
    assert by_name["link"]["type"] == "link" and by_name["link"]["target"] == "/etc/passwd"
    assert by_name["caf\ufffd.txt"]["b"] == b64u(b"caf\xe9.txt")
    assert (await listing(w, tmp_path, hidden=True, sort="size", desc=True))["total"] == 6
    stat = await do(w, "files.stat", path_b=b64u(raw))
    assert set(stat) >= {"path", "name", "type", "size", "mtime", "mode", "owner", "group", "mime", "can_read", "can_write"}
    assert stat["path_b"] == b64u(raw)
    assert await refused(w, "files.list", path="/nowhere", hidden=False, sort="name", desc=False, page=0) == ("not_found", "gone")
    assert (await refused(w, "files.stat", path="/a/../etc"))[0] == "bad_args"


@scenario
async def test_twenty_thousand_entries_are_quick(w, tmp_path):
    folder = tmp_path / "many"
    folder.mkdir()
    for number in range(20_000):
        (folder / f"file {number:05}.txt").touch()
    took = []
    for page in (0, 50, 99):
        began = time.perf_counter()
        found = await listing(w, folder, page=page)
        took.append(1000 * (time.perf_counter() - began))
        assert found["total"] == 20_000 and found["entries"][0]["name"] == f"file {page * 200:05}.txt"
        assert len(found["entries"]) == 200
    assert (await listing(w, folder, page=100))["entries"] == []
    if where := os.environ.get("VPC_MEASURE"):
        with open(where, "a", encoding="utf-8") as file:
            file.write(json.dumps({"list_20000_ms": [round(ms) for ms in took]}) + "\n")
    assert min(took) < 1000


@scenario
async def test_the_agent_goes_on_while_a_disk_is_slow(w, tmp_path):
    """A folder that does not answer (a network disk) must not stop the other areas."""
    from vpc.common import files as shared
    beats = []

    def slow(**args):
        time.sleep(1)
        return shared.stat(**args)

    async def beat():
        while True:
            beats.append(time.perf_counter())
            await asyncio.sleep(0.02)
    w.app.areas.handlers["files.stat"] = files._by(slow)
    beating = asyncio.ensure_future(beat())
    assert (await w.b.ask("req", act="files.stat", args={"path": "/etc"}))["ok"]
    beating.cancel()
    assert beats[-1] - beats[0] > 0.9 and max(b - a for a, b in zip(beats, beats[1:])) < 0.5


@scenario
async def test_read(w, tmp_path):
    note = tmp_path / "note.txt"
    note.write_text("eins\n")
    found = await do(w, "files.read", path=str(note), offset=0, limit=262144, tail=False)
    assert found["text"] == "eins\n" and not found["binary"] and found["size"] == 5 and len(found["sha256"]) == 64
    (tmp_path / "data.bin").write_bytes(b"\0\1\2")
    found = await do(w, "files.read", path=str(tmp_path / "data.bin"), offset=0, limit=2, tail=False)
    assert found["binary"] and base64.b64decode(found["b64"]) == b"\0\1" and "sha256" not in found


@scenario
async def test_the_files_tab_writes_no_text(w, tmp_path):
    """That is `code.save`, and `rfiles.write` as root."""
    note = tmp_path / "note.txt"
    note.write_text("eins\n")
    await refused(w, "files.write", path=str(note), text="zwei\n", sha256=hashlib.sha256(b"eins\n").hexdigest())
    assert note.read_text() == "eins\n"


@scenario
async def test_new_folder_rename_mode_delete(w, tmp_path):
    folder = tmp_path / "neu"
    await do(w, "files.mkdir", path=str(folder))
    assert await refused(w, "files.mkdir", path=str(folder)) == ("refused", "exists")
    (tmp_path / "other").touch()
    assert await refused(w, "files.rename", path=str(folder), name="other") == ("refused", "exists")
    await do(w, "files.rename", path=str(folder), name="alt")
    assert (tmp_path / "alt").is_dir()
    (tmp_path / "alt/x").touch()
    await do(w, "files.chmod", items=[str(tmp_path / "alt/x")], mode="600", recursive=False)
    assert oct((tmp_path / "alt/x").stat().st_mode & 0o777) == "0o600"
    assert await refused(w, "files.delete", items=[str(tmp_path / "alt")]) == ("refused", "typed")
    assert (await do(w, "files.delete", items=[str(tmp_path / "alt")], typed="alt"))["done"] == 2
    assert not (tmp_path / "alt").exists() and (tmp_path / "other").exists()


@scenario
async def test_copy_move_search_and_sizes_are_jobs(w, tmp_path):
    source, target = tmp_path / "from", tmp_path / "to"
    (source / "in").mkdir(parents=True)
    target.mkdir()
    (source / "in/Needle here.txt").write_text("one\nthe needle\n")
    (source / "big").write_bytes(b"x" * 100_000)
    job = await finished(w, await do(w, "files.copy", items=[str(source)], dest=str(target), overwrite=False))
    assert (job["state"], job["kind"], job["title"]) == ("done", "files.copy", "Copy from")
    assert (target / "from/in/Needle here.txt").read_text() == "one\nthe needle\n"
    job = await finished(w, await do(w, "files.copy", items=[str(source)], dest=str(target), overwrite=False))
    assert job["state"] == "failed" and "there already" in job["line"]
    job = await finished(w, await do(w, "files.move", items=[str(source / "big")], dest=str(target), overwrite=False))
    assert job["state"] == "done" and not (source / "big").exists() and (target / "big").stat().st_size == 100_000
    for content in (False, True):
        job = await finished(w, await do(w, "files.search", root=str(source), q="needle", content=content))
        row, = job["rows"]
        assert row["path"] == str(source / "in/Needle here.txt") and row["type"] == "file" and row["size"] == 15
        assert (row.get("line"), row.get("text")) == ((2, "the needle") if content else (None, None))
    job = await finished(w, await do(w, "files.du", path=str(target)))
    sizes = {row["path"]: row["bytes"] for row in job["rows"]}
    assert set(sizes) == {str(target), str(target / "from")} and sizes[str(target)] >= 100_000


@scenario
async def test_the_places(w, tmp_path):
    projects, downloads = tmp_path / "CODE", tmp_path / "home/Geladen"
    projects.mkdir()
    downloads.mkdir()
    (tmp_path / "home/.config").mkdir()
    (tmp_path / "home/.config/user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/Geladen"\n')
    w.app.config["projects_roots"] = [str(projects), "/nowhere"]
    assert await do(w, "files.places") == {"rows": [
        {"id": "home", "name": "Home", "path": str(tmp_path / "home")}, {"id": "projects", "name": "CODE", "path": str(projects)},
        {"id": "downloads", "name": "Geladen", "path": str(downloads)}, {"id": "trash", "name": "Trash"},
        {"id": "drives", "name": "Drives"}, {"id": "root", "name": "/", "path": "/"}]}


@scenario
async def test_one_folder_is_one_place(w, tmp_path):
    """Downloads switched off means the home folder itself; ~/CODE_FILES may be a link to a folder that is named too."""
    (tmp_path / "home/.config").mkdir()
    (tmp_path / "home/.config/user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/"\n')
    (tmp_path / "home/Documents/CODE").mkdir(parents=True)
    (tmp_path / "home/CODE").symlink_to(tmp_path / "home/Documents/CODE")
    w.app.config["projects_roots"] = [str(tmp_path / "home/Documents/CODE"), str(tmp_path / "home/CODE")]
    rows = (await do(w, "files.places"))["rows"]
    assert [row["id"] for row in rows] == ["home", "projects", "trash", "drives", "root"]


@scenario
async def test_the_folders_for_the_chat(w, tmp_path):
    """A damaged file of them must not take away the places, without which the tab shows nothing."""
    kept = os.path.join(w.app.state_dir, "chat-folders.json")
    for text, chat in (('{"folders": ["/a", "/b"]}', ["/a", "/b"]), ('{"folders": []}', None), ("[]", None), ("null", None),
                       ('{"folders": 5}', None), ('{"folders": ["/a", 7]}', ["/a"]), ("{", None)):
        with open(kept, "w", encoding="utf-8") as file:
            file.write(text)
        found = await do(w, "files.places")
        assert found["rows"][0]["id"] == "home" and found.get("chat") == chat, text


@scenario
async def test_a_locked_pc_shows_no_file(w, tmp_path):
    w.b = await w.browser("laptop")
    for act in files.HANDLERS:
        args = {"files.list": {"path": "/", "hidden": False, "sort": "name", "desc": False, "page": 0}}.get(act, {})
        assert (await refused(w, act, **args))[0] == "locked", act


def test_nothing_of_the_agent_reaches_the_process_of_a_job(tmp_path, monkeypatch):
    from vpc.agent import jobs
    monkeypatch.setenv("VPC_LEAK", "GEHEIM")
    given, real = [], jobs.start

    async def start(argv, env, **more):
        given.append(env)
        return await real(argv, env, **more)
    monkeypatch.setattr(jobs, "start", start)

    @scenario
    async def work(w, folder):
        await finished(w, await do(w, "files.du", path=str(folder)))
    work(tmp_path, monkeypatch)
    assert [set(env) for env in given] == [{"HOME", "LANG", "PATH"}]
