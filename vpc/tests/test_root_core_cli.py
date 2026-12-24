"""The command `vpc`, run as a program against a vpc-root in test mode."""

import asyncio
import json
import os
import re
import sys

import pytest

from vpc.root import cli
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401


async def vpc(it, *args: str, **env) -> tuple[int, str, str]:
    child = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        cli.__file__,
        *args,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={
            "VPC_TEST": "1",
            "VPC_ROOT_CONFIG": str(it.folder / "root.json"),
            "XDG_RUNTIME_DIR": str(it.folder),
            "PATH": "/usr/bin",
            **env,
        },
    )
    out, err = await asyncio.wait_for(child.communicate(), 20)
    return child.returncode, out.decode(), err.decode()


@scenario
async def test_status_lock_off_and_on(lab):
    async with lab() as it:
        phone = await it.ready()

        async def agent(reader, writer):
            assert json.loads(await reader.readline()) == {"cmd": "status", "args": {}}
            writer.write(b'{"ok": {"links": 6}}\n')
            writer.close()

        (it.folder / "vpc").mkdir()
        ctl = await asyncio.start_unix_server(agent, str(it.folder / "vpc" / "ctl.sock"))
        code, out, _ = await vpc(it, "status")
        assert code == 0 and re.search(r"Docketrun Assist: +on\n", out) and re.search(r"devices: +1\n", out)
        assert "door for browsers: open" in out and "links to the server: 6" in out
        ctl.close()
        assert (await vpc(it, "lock"))[0] == 0
        assert (await it.op("check", sid=phone.sid))["unlocked"] is False
        assert (await vpc(it, "off"))[0] == 0 and it.core.store.state["off"]
        code, out, _ = await vpc(it, "status")
        assert "off (sudo vpc on)" in out and "vpc-agent does not answer" in out
        assert (await vpc(it, "on"))[0] == 0 and not it.core.store.state["off"]


@scenario
async def test_pair_prints_a_code_that_works(lab):
    async with lab() as it:
        code, out, _ = await vpc(it, "pair")
        shown = re.search(r"^ {4}((?:[A-Z2-7]{4} ){6}[A-Z2-7]{2})$", out, re.M)
        assert code == 0 and shown
        await it.phone().pair(code=shown[1].replace(" ", ""))


@scenario
async def test_devices_shows_strange_names_as_they_are_written_and_removes(lab):
    async with lab() as it:
        phone = await it.ready("Ajay's phone")
        it.core.devices.change(phone.device, label="x\x1b[2Jy")  # as if it had got past us
        code, out, _ = await vpc(it, "devices")
        assert code == 0 and "'x\\x1b[2Jy'" in out and "\x1b" not in out and phone.device in out
        assert (await vpc(it, "remove", "0" * 16))[0] == 1
        assert (await vpc(it, "remove", phone.device))[0] == 0 and not it.core.devices.all


@scenario
async def test_log_shows_and_verifies(lab):
    async with lab() as it:
        await it.ready()
        code, out, _ = await vpc(it, "log")
        assert code == 0 and [line.split()[4] for line in out.splitlines()] == [
            "start",
            "lock_all",
            "pair",
            "auth",
            "unlock",
        ]
        code, out, _ = await vpc(it, "log", "--verify")
        assert (code, out) == (0, "The log is whole: 5 lines.\n")
        path = next((it.folder / "state" / "log").iterdir())
        path.write_text(path.read_text().replace("android", "ANDROID", 1))
        code, _, err = await vpc(it, "log", "--verify")
        assert code == 1 and "was changed" in err


@scenario
async def test_the_pin_is_typed_twice_and_stands_in_no_argument(lab, monkeypatch, capsys):
    async with lab() as it:
        monkeypatch.setenv("VPC_TEST", "1")
        monkeypatch.setenv("VPC_ROOT_CONFIG", str(it.folder / "root.json"))
        run = asyncio.get_running_loop().run_in_executor
        for typed, code in (([PIN, PIN + "1"], 1), (["111111", "111111"], 1), ([PIN, PIN], 0)):
            monkeypatch.setattr(cli.getpass, "getpass", lambda _, typed=typed: typed.pop(0))
            assert await run(None, cli.main, ["pin"]) == code
        said = capsys.readouterr()
        assert PIN not in said.out + said.err and it.core.pins.is_set
        with pytest.raises(SystemExit):
            cli.main(["pin", PIN])  # there is no way to hand it over as an argument


@scenario
async def test_on_the_screen_the_code_goes_in_through_standard_input(lab, monkeypatch, tmp_path):
    seen = {}

    def run(command, input=b"", **more):
        seen.update(command=command, input=input.decode())
        return type("Done", (), {"returncode": 0})

    monkeypatch.setattr(cli.subprocess, "run", run)
    cli.show("Title", "ABCD EFGH")
    assert seen["input"] == "Docketrun Assist\nTitle\nABCD EFGH" and "ABCD" not in " ".join(seen["command"])
    assert "/usr/bin/python3" in seen["command"] and compile(cli.SHOW, "show", "exec")


@scenario
async def test_without_a_service_it_says_so(lab):
    it = lab()
    code, out, err = await vpc(it, "status")
    assert code == 1 and "does not answer" in err and "Traceback" not in err and out == ""
    assert os.path.exists(cli.__file__)
