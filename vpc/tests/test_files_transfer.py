"""files.download and files.upload over HTTP: what arrives is what was sent, also when the line breaks."""
import hashlib
import io
import os
import socket
import zipfile

from test_agent_core_transfer import cut_after, put
from test_agent_core_world import eventually
from test_files_area import do, refused, scenario


async def got(w, url):
    async with w.http.get(f"http://agent{url}") as answer:
        return answer.status, answer.headers.get("Content-Disposition"), await answer.read()


@scenario
async def test_downloads(w, tmp_path):
    data = os.urandom(300_000)
    one, folder = tmp_path / "ä b.bin", tmp_path / "docs"
    one.write_bytes(data)
    (folder / "in").mkdir(parents=True)
    (folder / "in/x.txt").write_text("x")
    (folder / "secret").symlink_to("/etc/passwd")
    answer = await do(w, "files.download", items=[str(one)])
    assert answer["name"] == "ä b.bin" and answer["url"].startswith("/dl/")
    assert await got(w, answer["url"]) == (200, "attachment; filename*=UTF-8''%C3%A4%20b.bin", data)
    assert (await got(w, answer["url"]))[0] == 404                              # good once
    answer = await do(w, "files.download", items=[str(folder)])
    assert answer["name"] == "docs.zip"
    inside = zipfile.ZipFile(io.BytesIO((await got(w, answer["url"]))[2]))
    assert inside.testzip() is None and "docs/in/x.txt" in inside.namelist() and "docs/secret" not in inside.namelist()
    answer = await do(w, "files.download", items=[str(one), str(folder)])
    assert answer["name"] == f"{tmp_path.name}.zip"
    assert zipfile.ZipFile(io.BytesIO((await got(w, answer["url"]))[2])).read("ä b.bin") == data
    (tmp_path / "way").symlink_to(one)
    assert (await got(w, (await do(w, "files.download", items=[str(tmp_path / "way")]))["url"]))[2] == data
    shut = tmp_path / "shut"
    shut.write_text("x")
    shut.chmod(0)
    assert await refused(w, "files.download", items=[str(shut)]) == ("refused", "permission")
    assert (await refused(w, "files.download", items=[str(tmp_path / "gone")]))[0] == "not_found"
    assert (await refused(w, "files.download", items=[]))[0] == "bad_args"
    with socket.socket(socket.AF_UNIX) as plug:
        plug.bind(str(tmp_path / "s"))
        assert (await refused(w, "files.download", items=[str(tmp_path / "s")]))[0] == "refused"


@scenario
async def test_what_would_break_on_the_way_is_refused_before(w, tmp_path):
    """Once the address is given, a fault is only a download that breaks off."""
    (tmp_path / "a").write_text("x")
    (tmp_path / "dir").mkdir()
    (tmp_path / "all").symlink_to("/")
    assert await refused(w, "files.download", items=[str(tmp_path / "a"), str(tmp_path / "gone")]) == ("not_found", "gone")
    for items in (["/"], [str(tmp_path / "all")], [str(tmp_path / "a"), "/"]):
        answer = await w.b.req("files.download", items=items)
        assert (answer.get("code"), answer.get("msg")) == ("refused", "Not the whole disk."), items


@scenario
async def test_chosen_links_bring_what_they_lead_to(w, tmp_path):
    """As a single one does. ~/CODE_FILES of girni is a link, and a zip of two links was empty."""
    (tmp_path / "one").write_text("1")
    (tmp_path / "real").mkdir()
    (tmp_path / "real/x").write_text("x")
    (tmp_path / "real/inside").symlink_to("/etc/passwd")
    (tmp_path / "to file").symlink_to(tmp_path / "one")
    (tmp_path / "to folder").symlink_to(tmp_path / "real")
    (tmp_path / "dead").symlink_to("/nowhere")
    answer = await do(w, "files.download", items=[str(tmp_path / name) for name in ("to file", "to folder", "dead")])
    inside = zipfile.ZipFile(io.BytesIO((await got(w, answer["url"]))[2]))
    assert sorted(inside.namelist()) == ["one", "real/", "real/x"] and inside.read("one") == b"1"
    assert await refused(w, "files.download", items=[str(tmp_path / "dead")] * 2) == ("not_found", "gone")
    (tmp_path / "all").symlink_to("/")
    assert (await refused(w, "files.download", items=[str(tmp_path / "all"), str(tmp_path / "one")]))[0] == "refused"


@scenario
async def test_an_upload(w, tmp_path):
    args = {"dir": str(tmp_path), "name": "x.txt", "size": 5, "mtime": 1700000000000, "overwrite": False}
    answer = await do(w, "files.upload", **args)
    assert answer["url"].startswith("/up/") and answer["offset"] == 0
    assert await put(w, answer["url"], b"hello") == (200, {"saved": str(tmp_path / "x.txt")})
    assert (tmp_path / "x.txt").read_text() == "hello"
    assert await refused(w, "files.upload", **args) == ("refused", "exists")
    assert (await refused(w, "files.upload", **{**args, "name": "../x"}))[0] == "bad_args"


@scenario
async def test_an_upload_that_is_cut_three_times_arrives_whole(w, tmp_path):
    """Its checksum says so. And nothing is overwritten that got the name in the meantime."""
    data = os.urandom(3_000_000)                                # as long as cut_after() announces
    args = {"dir": str(tmp_path), "name": "film.mp4", "size": len(data), "mtime": 1700000000000, "overwrite": False}
    offsets = []
    for piece in (700_000, 1, 900_001):
        answer = await do(w, "files.upload", **args)
        offsets.append(answer["offset"])
        await cut_after(w, answer["url"], answer["offset"], data[answer["offset"]:answer["offset"] + piece])
        await eventually(lambda: not w.app.transfers._running)
        assert not (tmp_path / "film.mp4").exists()             # half a file never has its name
    answer = await do(w, "files.upload", **args)
    assert offsets == [0, 700_000, 700_001] and answer["offset"] == 1_600_002
    assert (await put(w, answer["url"], data[1_600_002:], 1_600_002))[1] == {"saved": str(tmp_path / "film.mp4")}
    assert hashlib.sha256((tmp_path / "film.mp4").read_bytes()).digest() == hashlib.sha256(data).digest()
    second = {**args, "name": "other.mp4"}
    answer = await do(w, "files.upload", **second)
    (tmp_path / "other.mp4").write_text("came first")
    status, said = await put(w, answer["url"], data)
    assert status == 400 and said["extra"]["reason"] == "exists"
    assert (tmp_path / "other.mp4").read_text() == "came first"
