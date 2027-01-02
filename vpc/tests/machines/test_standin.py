"""The stand-ins on this PC, without a machine: the front built from the tree, a PC of the test (vpc-root, the agent and
its door from the tree, in their test mode), its certificate from Pebble over the front, and his phone as `Device`."""
import asyncio
import os
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import aiohttp
import pytest

from vpc.tests.machines import image, names, standin
from vpc.tests.machines.device import Device, Refused
from vpc.tests.machines.fakes.localpc import LocalPC
from vpc.tests.machines.fakes.web import Web

REPO = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.skipif(not shutil.which("go"), reason="the front and the door are built with Go")


@pytest.fixture(scope="module", autouse=True)
def home(tmp_path_factory):
    """An authority and an identity of the test's own; what is built is shared with the real runs."""
    folder = tmp_path_factory.mktemp("machines")
    kept = image.HOME
    image.authority(folder), image.identity(folder)
    patch = pytest.MonkeyPatch()
    patch.setattr(image, "authority", lambda home=folder, real=image.authority: real(folder))
    patch.setattr(image, "identity", lambda home=folder, real=image.identity: real(folder))
    yield kept
    patch.undo()


def test_front_door_agent_and_device_talk(monkeypatch):
    folder = Path(tempfile.mkdtemp(prefix="vpcm"))           # short: a socket path holds 107 bytes

    async def run():
        async with standin.Standins(folder) as s:
            s.telegram.say("/start", user=s.who["owner"])
            trust = ssl.create_default_context(cafile=str(s.ca))
            async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=trust)) as web:
                speed = f"https://localhost:{s.forwards[standin.SPEED]}"
                async with web.get(f"{speed}/__down?bytes=70000") as answer:
                    assert len(await answer.read()) == 70000
                async with web.post(f"{speed}/__up", data=b"x" * 100_000) as answer:
                    assert answer.status == 200
                async with web.get(f"{speed}/cdn-cgi/trace") as answer:
                    assert "ip=203.0.113.9" in await answer.text()
                async with web.get(f"https://localhost:{s.forwards[standin.PUSH]}/kept") as answer:
                    assert await answer.json(content_type=None) == []
            assert set(s.forwards) == {names.DOMAIN, standin.TELEGRAM, standin.PUSH, standin.SPEED, standin.PIP,
                                       *standin.ACME_NAMES}
            async with LocalPC(s, folder) as pc:
                async def certificate():
                    async with Device(s, s.who["host"]) as phone:
                        async with phone.http.get(phone.url("/healthz")) as answer:
                            return (await answer.text()).strip() == "ok"
                await pc.until(certificate, "a certificate of Pebble, ordered by the door over the front", 90)
                await asyncio.to_thread(pc.admin, "pin", new_pin=s.who["pin"])
                async with Device(s, s.who["host"]) as phone:
                    code = (await asyncio.to_thread(pc.admin, "pair"))["code"]
                    ready = await phone.pair(code)
                    assert ready["device"]["door"] == "web" and phone.hello["host"] == s.who["host"]
                    with pytest.raises(Refused) as locked:
                        await phone.act("vpc.prefs.set", {"key": "pins", "value": '["wifi"]'})
                    assert locked.value.code == "locked"
                    with pytest.raises(Refused) as wrong:
                        await phone.unlock("135790")
                    assert wrong.value.code == "wrong_pin"
                    assert (await phone.unlock(s.who["pin"]))["unlocked_until"] > time.time()
                    await phone.act("vpc.prefs.set", {"key": "pins", "value": '["wifi"]'})
                    assert [row["this"] for row in (await phone.topic("devices"))["rows"]] == [True]
                    assert (await phone.act("vpc.audit", {"limit": 20}))["rows"]     # signed: vpc-root answers

                async def told():
                    return any("New device" in sent.get("text", "") for sent in s.telegram.sent)
                await pc.until(told, "the message about the new device, over TLS to the Telegram stand-in")
        assert s.front.process.returncode is not None and s.acme.process.returncode is not None

    try:
        asyncio.run(asyncio.wait_for(run(), 200))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


KILLED = """
import asyncio, sys
from pathlib import Path
from vpc.tests.machines import image, standin
home = Path(sys.argv[1])
image.authority = lambda real=image.authority: real(home)
image.identity = lambda real=image.identity: real(home)

async def main():
    async with standin.Standins(Path(sys.argv[2])) as s:
        print(s.front.process.pid, s.acme.process.pid, flush=True)
        await asyncio.sleep(600)

asyncio.run(main())
"""


def test_the_parts_end_with_a_runner_that_is_killed(tmp_path):
    image.authority(tmp_path), image.identity(tmp_path)
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    runner = subprocess.Popen([sys.executable, "-B", "-c", KILLED, str(tmp_path), str(tmp_path)], env=env, cwd=REPO,
                              stdout=subprocess.PIPE, text=True)
    try:
        pids = [int(word) for word in runner.stdout.readline().split()]
        assert len(pids) == 2 and all(Path(f"/proc/{pid}").exists() for pid in pids)
    finally:
        os.kill(runner.pid, signal.SIGKILL)
        runner.wait()
    for _ in range(100):
        if not any(Path(f"/proc/{pid}/cmdline").exists() and Path(f"/proc/{pid}/cmdline").read_bytes()
                   for pid in pids):
            return
        time.sleep(0.05)
    pytest.fail("the front or Pebble lives on after its runner was killed")


def question(name: str, kind: int = 1) -> bytes:
    labels = b"".join(bytes([len(part)]) + part.encode() for part in name.split("."))
    return b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + labels + b"\x00" + bytes([0, kind, 0, 1])


def test_the_line_that_a_setup_is_given_is_the_key_tools_own(tmp_path):
    from vpc.install import line
    who = image.identity(tmp_path)
    folder = standin.server_keys(who)
    assert folder.parent == Path(who["link_cert"]).parent               # each identity has its own server
    read = line.read((folder / "line").read_text().strip())
    assert (read["domain"], read["join"]) == (names.DOMAIN, who["join"])
    assert read["front"] == {"addr": f"pc.{names.DOMAIN}:443", "cert_sha256": who["cert_sha256"]}
    env = (folder / "server.env").read_text()
    assert f"{who['host']}=" in env and "JOIN_KEYS=" in env and who["front_key"] not in env
    standin.server_keys(who)                                            # a second run of the same PC changes nothing
    assert (folder / "server.env").read_text() == env


def test_names_below_the_domain_lead_to_the_front(tmp_path):
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n10.0.2.100 machines.internal # vpc-test\n10.0.2.101 other\n")
    to = names.address(str(hosts))
    assert to == "10.0.2.100"
    made = names.answer(question("pc-abc.machines.internal"), to)
    assert made[:2] == b"\x12\x34" and made[3] & 15 == 0 and made[7] == 1 and made[-4:] == bytes([10, 0, 2, 100])
    assert names.answer(question("machines.internal"), to)[7] == 1
    six = names.answer(question("pc-abc.machines.internal", 28), to)          # AAAA: known name, no such record
    assert six[3] & 15 == 0 and six[7] == 0
    for outside in ("example.com", "evilmachines.internal"):
        refused = names.answer(question(outside), to)
        assert refused[3] & 15 == 3 and refused[7] == 0
    assert names.answer(question("a.machines.internal"), None)[3] & 15 == 3     # no front: nothing answers
    assert names.answer(b"junk", to) is None


def test_the_mirror_of_wheels_is_an_index_that_pip_reads(tmp_path):
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    with zipfile.ZipFile(wheels / "Vpc_Test.thing-1.0-py3-none-any.whl", "w") as made:
        made.writestr("vpc_test_thing/__init__.py", "")
        made.writestr("vpc_test_thing-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: vpc-test-thing\nVersion: 1.0\n")
        made.writestr("vpc_test_thing-1.0.dist-info/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        made.writestr("vpc_test_thing-1.0.dist-info/RECORD", "")

    async def run():
        async with Web(wheels) as web:
            async with aiohttp.ClientSession() as http:
                async with http.get(f"http://127.0.0.1:{web.port}/simple/vpc-test-thing/") as answer:
                    page = await answer.text()
                async with http.get(f"http://127.0.0.1:{web.port}/wheels/../test_standin.py") as answer:
                    assert answer.status == 404
            link = page.split('href="')[1].split('"')[0]
            got = await asyncio.create_subprocess_exec(
                "uv", "pip", "install", "--quiet", "--target", str(tmp_path / "site"), "--no-cache",
                "--index-url", f"http://127.0.0.1:{web.port}/simple/", "vpc-test-thing")
            assert await got.wait() == 0
            assert "#sha256=" in link
    asyncio.run(run())
    assert (tmp_path / "site/vpc_test_thing/__init__.py").is_file()


def test_the_mirror_takes_the_wheels_of_a_second_python_later(tmp_path):
    """Two PCs of one case run two Ubuntus: the second brings its wheels when it comes."""
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (second / "later_thing-1.0-py3-none-any.whl").write_bytes(b"made up")

    async def run():
        async with Web(first) as web:
            web.more.append(second)
            async with aiohttp.ClientSession() as http:
                async with http.get(f"http://127.0.0.1:{web.port}/simple/later-thing/") as answer:
                    assert answer.status == 200 and "later_thing-1.0" in await answer.text()
                async with http.get(f"http://127.0.0.1:{web.port}/wheels/later_thing-1.0-py3-none-any.whl") as answer:
                    assert await answer.read() == b"made up"
    asyncio.run(run())


def test_what_the_preparation_writes_into_a_machine_is_on_its_disk():
    """A case may cut the power at once (`join.off`): without a sync Pebble's root was an empty file afterwards."""
    ran = []

    class Machine:
        async def put(self, *_):
            ran.append("put")

        async def run(self, command, **_):
            ran.append(command)
            return 0, "", ""

    stand = standin.Standins.__new__(standin.Standins)
    stand.acme = SimpleNamespace(root=Path("root.pem"))
    asyncio.run(stand.prepare(Machine()))
    assert ran[0] == "put" and ran[-1].rstrip().endswith("sync"), ran
