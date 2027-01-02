"""Printers from recorded `lpstat` output of mercy, and the camera against a stand-in of face-guard and of ffmpeg. No
job is printed and no picture is taken."""
import asyncio
import base64

import pytest
from aiohttp import web
from vpc.agent.context import VpcError
from vpc.agent.devices import camera, printers
from vpc.tests.data.net_dev.fakes import FakeCtx

LPSTAT = """printer IT4R is idle.  enabled since Thu Dec 10 12:33:15 2026
printer IT4R-2 now printing IT4R-2-12.  enabled since Mon Aug 24 01:10:36 2026
printer TVSE-raw disabled since Sat Aug  8 06:16:24 2026 -
\tUnplugged or turned off
system default destination: IT4R
"""
JOBS = "IT4R-2-12              mercy             1024   Wed 23 Dec 2026 10:00:00\n"
LPQ = ("no entries\nRank    Owner   Job     File(s)                         Total Size\n"
       "active  mercy   12      invoice (final).pdf             1024 bytes\n")
RUNS = [(["lpstat", "-p", "-d"], LPSTAT), (["lpstat", "-o"], JOBS), (["lpq", "-a"], LPQ),
        (["/usr/sbin/cupsdisable"], ""), (["/usr/sbin/cupsenable"], ""), (["/usr/sbin/lpadmin"], ""),
        (["cancel"], ""), (["lp"], "")]
JPEG = b"\xff\xd8\xff\xe0 a picture \xff\xd9"


def run(handler, ctx=None, **args):
    return asyncio.run(handler(ctx or FakeCtx(runs=RUNS), args))


def test_queues_state_reason_default_and_jobs_with_their_file():
    rows = run(printers.read)["rows"]
    assert [(r["name"], r["state"], r["default"]) for r in rows] == [
        ("IT4R", "idle", True), ("IT4R-2", "printing", False), ("TVSE-raw", "stopped", False)]
    assert rows[2]["reason"] == "Unplugged or turned off"
    assert rows[1]["jobs"] == [{"id": "IT4R-2-12", "title": "invoice (final).pdf", "user": "mercy", "size": 1024}]


def test_a_pc_without_a_printer_is_empty():
    none = FakeCtx(runs=[(["lpstat", "-p", "-d"], 1, "", "lpstat: No destinations added.\n"),
                         (["lpstat", "-o"], ""), (["lpq"], "no entries\n")])
    assert run(printers.read, none) == {"rows": []}


def test_each_action_calls_the_cups_program(tmp_path, monkeypatch):
    page, file = tmp_path / "test.pdf", tmp_path / "a file.pdf"
    page.write_text("x")
    file.write_text("x")
    monkeypatch.setattr(printers, "TESTPAGE", str(page))
    monkeypatch.setattr(printers, "USER_OPTIONS", str(tmp_path / "no lpoptions"))     # not those of the PC that tests
    ctx = FakeCtx(runs=RUNS)
    run(printers.pause, ctx, printer="IT4R")                                    # print.pause
    run(printers.resume, ctx, printer="IT4R")                                   # print.resume
    run(printers.make_default, ctx, printer="IT4R-2")                          # print.default
    run(printers.remove, ctx, printer="TVSE-raw")                               # print.remove
    run(printers.cancel, ctx, job="IT4R-2-12")                                  # print.cancel
    run(printers.testpage, ctx, printer="IT4R")                                 # print.testpage
    run(printers.print_file, ctx, printer="IT4R", path=str(file))              # print.file
    done = [argv for argv in ctx.ran if argv[0] != "lpstat"]
    assert done == [["/usr/sbin/cupsdisable", "IT4R"], ["/usr/sbin/cupsenable", "IT4R"],
                    ["/usr/sbin/lpadmin", "-d", "IT4R-2"], ["/usr/sbin/lpadmin", "-x", "TVSE-raw"],
                    ["cancel", "IT4R-2-12"], ["lp", "-d", "IT4R", "--", str(page)],
                    ["lp", "-d", "IT4R", "--", str(file)]]


@pytest.mark.parametrize("handler, args", [
    (printers.pause, {"printer": "-a"}), (printers.remove, {"printer": "nope"}), (printers.cancel, {"job": "IT4R-99"}),
    (printers.print_file, {"printer": "IT4R", "path": "/no/such/file"})])
def test_what_cups_does_not_list_is_never_touched(handler, args):
    ctx = FakeCtx(runs=RUNS)
    with pytest.raises(VpcError):
        run(handler, ctx, **args)
    assert all(argv[0] == "lpstat" for argv in ctx.ran)


def test_the_camera_list_leaves_out_the_node_that_takes_no_pictures(tmp_path, monkeypatch):
    for name in ("video0", "video1"):
        (tmp_path / name).write_text("")
    by_id = tmp_path / "by-id"
    by_id.mkdir()
    (by_id / "usb-Cam-video-index0").symlink_to(tmp_path / "video0")
    monkeypatch.setattr(camera, "DEV", str(tmp_path))
    monkeypatch.setattr(camera, "BY_ID", str(by_id))
    kinds = {"video0": camera.CAPTURE, "video1": 0x800000}                # the second carries data about pictures
    monkeypatch.setattr(camera, "_ask", lambda path: ("USB Camera", kinds[path.rsplit("/", 1)[1]]))
    found = asyncio.run(camera.cameras(FakeCtx(), {}))
    assert found == {"rows": [{"id": "usb-Cam-video-index0", "name": "USB Camera"}]}


def test_a_name_too_long_for_the_contract_gives_way_to_the_node(tmp_path, monkeypatch):
    (tmp_path / "video0").write_text("")
    by_id = tmp_path / "by-id"
    by_id.mkdir()
    (by_id / ("usb-" + "x" * 120)).symlink_to(tmp_path / "video0")
    monkeypatch.setattr(camera, "DEV", str(tmp_path))
    monkeypatch.setattr(camera, "BY_ID", str(by_id))
    monkeypatch.setattr(camera, "_ask", lambda path: ("Cam", camera.CAPTURE))
    assert [c["id"] for c in camera.devices()] == ["video0"]


def test_the_capability_answer_of_the_kernel_is_read_at_its_places(monkeypatch):
    def answer(fd, request, buffer):
        assert request == 0x80685600 and len(buffer) == 104
        buffer[16:48] = b"Cam\0".ljust(32, b"\0")
        buffer[84:92] = (0x80000001).to_bytes(4, "little") + (0x4200001).to_bytes(4, "little")
    monkeypatch.setattr(camera.fcntl, "ioctl", answer)
    assert camera.describe(3) == ("Cam", 0x4200001)                  # what this node can, not the whole device


def one_camera(monkeypatch):
    monkeypatch.setattr(camera, "devices", lambda: [{"id": "cam0", "name": "Cam", "path": "/dev/video0"}])


def snapshot(ctx, face_guard=None, grabbed=()):
    """Takes `cam0` with a stand-in of face-guard on 127.0.0.1 and of ffmpeg."""
    ran = []

    async def grab(argv):
        ran.append(argv)
        return grabbed[len(ran) - 1] if len(grabbed) >= len(ran) else b""

    async def go(monkeypatch):
        async def frame(request):
            if face_guard is None:
                return web.Response(status=404)
            assert request.headers["X-Face-Guard"] == "1" and request.query["raw"] == "1"
            return web.Response(body=face_guard, content_type="image/jpeg")
        app = web.Application()
        app.router.add_get("/api/snapshot.jpg", frame)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        monkeypatch.setattr(camera, "FACE_GUARD", f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
                                                  "/api/snapshot.jpg?raw=1")
        monkeypatch.setattr(camera, "grab", grab)
        try:
            return await camera.snapshot(ctx, {"id": "cam0"})          # cam.snapshot
        finally:
            await runner.cleanup()
    with pytest.MonkeyPatch.context() as monkeypatch:
        one_camera(monkeypatch)
        return asyncio.run(go(monkeypatch)), ran


def test_the_picture_comes_from_face_guard_and_leaves_one_audit_line_and_nothing_else(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ctx = FakeCtx()
    answer, ran = snapshot(ctx, face_guard=JPEG)
    assert base64.urlsafe_b64decode(answer["jpeg"] + "==") == JPEG and ran == []
    assert ctx.logged == [("camera", {"id": "cam0"})]
    assert list(tmp_path.iterdir()) == []                               # nothing was written


def test_without_face_guard_ffmpeg_takes_one_frame_and_tries_without_mjpeg(monkeypatch):
    ctx = FakeCtx()
    answer, ran = snapshot(ctx, grabbed=[b"", JPEG])
    assert base64.urlsafe_b64decode(answer["jpeg"] + "==") == JPEG
    assert "-input_format" in ran[0] and "-input_format" not in ran[1]
    assert ran[1][-1] == "pipe:1" and "-frames:v" in ran[1] and "/dev/video0" in ran[1]


def test_no_picture_is_said_so_and_logs_nothing():
    ctx = FakeCtx()
    with pytest.raises(VpcError, match="no picture"):
        snapshot(ctx, grabbed=[b"text, not a picture", b""])
    assert ctx.logged == []


def test_a_camera_that_is_not_there_is_not_found(monkeypatch):
    one_camera(monkeypatch)
    with pytest.raises(VpcError) as unknown:
        run(camera.snapshot, FakeCtx(), id="other")
    assert unknown.value.code == "not_found"
